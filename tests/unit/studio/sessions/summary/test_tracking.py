"""Unit tests for :mod:`kohakuterrarium.studio.sessions.summary.tracking`."""

from kohakuterrarium.studio.sessions.lifecycle import start_creature
from kohakuterrarium.studio.sessions.summary import tracking
from kohakuterrarium.studio.sessions.summary.record import read_summary
from kohakuterrarium.studio.sessions.summary.sources import LLM_MARKER
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.testing.llm import ScriptEntry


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
