"""Unit tests for :mod:`kohakuterrarium.studio.sessions.summary.tracking`."""

import asyncio

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.identity.session_summary import save_settings
from kohakuterrarium.studio.sessions.lifecycle import start_creature, stop_session
from kohakuterrarium.studio.sessions.summary import tracking
from kohakuterrarium.studio.sessions.summary.record import read_summary
from kohakuterrarium.studio.sessions.summary.sources import LLM_MARKER
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from tests.helpers.waiting import wait_until


class _Keyed(ScriptedLLM):
    """A model that is refused until it has read the key that is saved now."""

    saved = key = "old"

    def reload_credentials(self) -> bool:
        before, self.key = self.key, self.saved
        return self.key != before

    async def chat(self, *args, **kwargs):
        if self.key == "old":
            raise PermissionError("the key was refused")
        async for part in super().chat(*args, **kwargs):
            yield part


async def _chat(service, cid, text):
    async for _ in service.chat(cid, text):
        pass


async def test_a_started_creature_session_is_summarized_after_its_turn(
    tmp_path, scripted, creature_dir
):
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    service = LocalTerrariumService(engine)
    try:
        session = await start_creature(service, config_path=str(creature_dir))
        store = engine._session_stores[session.session_id]
        hook = tracking.hook_of(store)
        assert hook is not None
        tracking.track(engine)
        assert tracking.hook_of(store) is hook
        await _chat(
            service, session.creatures[0]["creature_id"], "Draft the release notes"
        )
        await hook.idle()
        summary = read_summary(store)
        assert (summary["text"], summary["source"], summary["at_turn"]) == (
            "Draft the release notes",
            "heuristic",
            1,
        )
    finally:
        await engine.shutdown()


async def test_without_a_separate_provider_the_session_model_is_never_shared(
    tmp_path, scripted, creature_dir, monkeypatch
):
    monkeypatch.setenv("KT_SESSION_SUMMARY_SOURCE", "llm")
    scripted["script"] = [ScriptEntry("Should not be used", match=LLM_MARKER), "OK."]
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    service = LocalTerrariumService(engine)
    try:
        session = await start_creature(service, config_path=str(creature_dir))
        store = engine._session_stores[session.session_id]
        creature = engine.get_creature(session.creatures[0]["creature_id"])
        await _chat(service, creature.creature_id, "Draft the release notes")
        await tracking.hook_of(store).idle()
        summary = read_summary(store)
        assert (summary["text"], summary["source"]) == (
            "Draft the release notes",
            "heuristic",
        )
        sent = [m for log in creature.agent.llm.call_log for m in log]
        assert not any(LLM_MARKER in str(m.get("content")) for m in sent)
    finally:
        await engine.shutdown()


async def test_a_summary_is_written_with_the_key_saved_since(
    tmp_path, scripted, creature_dir, monkeypatch
):
    monkeypatch.setenv("KT_SESSION_SUMMARY_SOURCE", "llm")
    save_settings({"source": "llm", "every_n_turns": 1})
    writer = _Keyed(["The notes are written"] * 4)
    monkeypatch.setattr(tracking, "summary_llm", lambda *_: writer)
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    service = LocalTerrariumService(engine)
    try:
        session = await start_creature(service, config_path=str(creature_dir))
        store = engine._session_stores[session.session_id]
        cid = session.creatures[0]["creature_id"]
        await _chat(service, cid, "Draft the release notes")
        await tracking.hook_of(store).idle()
        assert read_summary(store)["source"] == "heuristic"
        writer.saved = "new"
        await _chat(service, cid, "Go on")
        await tracking.hook_of(store).idle()
        assert read_summary(store)["text"] == "The notes are written"
    finally:
        await engine.shutdown()


@pytest.mark.parametrize("ends_by", ["closing KT", "ending the session"])
async def test_a_summary_under_way_counts_whatever_becomes_of_the_session(
    tmp_path, scripted, creature_dir, monkeypatch, ends_by
):
    """The service charges for it; the user would read a sum that is too small."""
    monkeypatch.setenv("KT_SESSION_SUMMARY_SOURCE", "llm")
    save_settings({"source": "llm", "every_n_turns": 1})
    usage = {"prompt_tokens": 700, "completion_tokens": 7, "total_tokens": 707}
    entry = ScriptEntry("Release notes", usage=usage, delay_per_chunk=60)
    writer = ScriptedLLM([entry])
    monkeypatch.setattr(tracking, "summary_llm", lambda *_: writer)
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    service = LocalTerrariumService(engine)
    try:
        session = await start_creature(service, config_path=str(creature_dir))
        cid = session.creatures[0]["creature_id"]
        path = engine._session_stores[session.session_id].path
        await _chat(service, cid, "Draft the release notes")
        await wait_until(lambda: writer.call_count, what="the summary to be asked for")
        if ends_by == "ending the session":
            await stop_session(service, session.session_id)
    finally:
        await asyncio.wait_for(engine.shutdown(), 20)
    store = SessionStore.open_to_read(path)
    rows = [
        event
        for agent in store.discover_agents_from_events()
        for event in store.get_events(agent)
        if event["type"] == "subagent_token_usage"
    ]
    store.close()
    assert [(one["name"], one["prompt_tokens"]) for one in rows] == [
        (tracking.ROLE, 700)
    ]
