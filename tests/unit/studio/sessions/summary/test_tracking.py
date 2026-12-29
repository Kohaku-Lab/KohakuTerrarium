"""The model that writes the titles of the sessions of an engine, and what it costs."""

import asyncio
from contextlib import closing
from types import SimpleNamespace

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


@pytest.fixture
async def talk(tmp_path, scripted, creature_dir, monkeypatch):
    """A session whose title a model is to write after each turn."""
    monkeypatch.setenv("KT_SESSION_SUMMARY_SOURCE", "llm")
    save_settings({"source": "llm", "every_n_turns": 1})
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    service = LocalTerrariumService(engine)
    session = await start_creature(service, config_path=str(creature_dir))
    creature = engine.get_creature(session.creatures[0]["creature_id"])
    store = creature.agent.session_store
    # Another session that starts asks for no second title of this one.
    await start_creature(service, config_path=str(creature_dir))

    async def say(text):
        async for _ in service.chat(creature.creature_id, text):
            pass

    async def titled():
        await tracking.hook_of(store).idle()
        return read_summary(store)

    yield SimpleNamespace(
        service=service,
        session_id=session.session_id,
        creature=creature,
        path=store.path,
        say=say,
        titled=titled,
    )
    await asyncio.wait_for(engine.shutdown(), 30)


async def test_the_model_of_the_creature_is_never_asked_for_a_title(talk):
    """Its next answer would be the one to that question."""
    await talk.say("Draft the release notes")
    title = await talk.titled()
    assert (title["text"], title["source"]) == ("Draft the release notes", "heuristic")
    assert LLM_MARKER not in str(talk.creature.agent.llm.call_log)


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


async def test_a_title_is_written_with_the_key_saved_since(talk, monkeypatch):
    writer = _Keyed(["The notes are written"] * 4)
    monkeypatch.setattr(tracking, "summary_llm", lambda *_: writer)
    await talk.say("Draft the release notes")
    assert (await talk.titled())["source"] == "heuristic"
    writer.saved = "new"
    await talk.say("Go on")
    assert (await talk.titled())["text"] == "The notes are written"
    assert writer.call_count == 1, "once for each turn"


@pytest.mark.parametrize("ends_by", ["closing KT", "ending the session"])
async def test_a_title_under_way_counts_whatever_becomes_of_the_session(
    talk, monkeypatch, ends_by
):
    """The service charges for it; the user would read a sum that is too small."""
    usage = {"prompt_tokens": 700, "completion_tokens": 7, "total_tokens": 707}
    entry = ScriptEntry("Release notes", usage=usage, delay_per_chunk=60)
    writer = ScriptedLLM([entry])
    monkeypatch.setattr(tracking, "summary_llm", lambda *_: writer)
    await talk.say("Draft the release notes")
    await wait_until(lambda: writer.call_count, what="the title to be asked for")
    if ends_by == "ending the session":
        await stop_session(talk.service, talk.session_id)
    else:
        await asyncio.wait_for(talk.service.engine.shutdown(), 30)
    with closing(SessionStore.open_to_read(talk.path)) as store:
        rows = [
            (event["name"], event["prompt_tokens"])
            for agent in store.discover_agents_from_events()
            for event in store.get_events(agent)
            if event["type"] == "subagent_token_usage"
        ]
    assert rows == [(tracking.ROLE, 700)]
