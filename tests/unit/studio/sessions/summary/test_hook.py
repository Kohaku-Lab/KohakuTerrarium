"""When a session and its side conversations get a new title."""

import asyncio

import pytest

from kohakuterrarium.session.output.output import SessionOutput
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.identity.session_summary import SummarySettings
from kohakuterrarium.studio.sessions.summary.hook import SummaryHook
from kohakuterrarium.studio.sessions.summary.record import read_summary
from kohakuterrarium.studio.sessions.summary.writer import count_turns
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry


@pytest.fixture
def store(tmp_path):
    s = SessionStore(str(tmp_path / "s.kohakutr"))
    s.init_meta("s", "agent", "", str(tmp_path), ["main", "helper"])
    s.save_conversation("main", [{"role": "user", "content": "Plan the migration"}])
    yield s
    s.close(update_status=False)


def _hook(store, settings, llm=None):
    return SummaryHook(
        store,
        loop=asyncio.get_running_loop(),
        llm_for=lambda agent, s: llm,
        settings=lambda: settings,
    )


async def _settle(hook):
    await asyncio.sleep(0)
    await hook.idle()


class _Gated(ScriptedLLM):
    """A model whose answers wait for ``release``; how many wait at once is known."""

    def __init__(self, script):
        super().__init__(script)
        self.started, self.release = asyncio.Event(), asyncio.Event()
        self.active = self.max_active = 0

    async def chat(self, *args, **kwargs):
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        try:
            self.started.set()
            await self.release.wait()
            async for chunk in super().chat(*args, **kwargs):
                yield chunk
        finally:
            self.active -= 1


async def test_only_an_end_of_a_turn_of_the_first_creature_counts(store):
    hook = _hook(store, SummarySettings("heuristic", 5, ""))
    store.append_event("main", "text", {"content": "ignored"})
    store.append_event("helper", "processing_end", {})
    # A new branch repeats the turns before it.
    store.append_event("main", "processing_end", {"carried": True})
    await _settle(hook)
    assert (read_summary(store), count_turns(store)) == ({}, 0)
    store.append_event("main", "processing_end", {})
    await _settle(hook)
    assert read_summary(store)["text"] == "Plan the migration"
    hook.detach()


async def test_what_happens_while_a_title_is_written_is_in_one_more(store):
    llm = _Gated(["First title", "Second title"])
    hook = _hook(store, SummarySettings("llm", 1, ""), llm)
    store.append_event("main", "processing_end", {})
    await asyncio.wait_for(llm.started.wait(), 10)
    store.append_event("main", "processing_end", {})
    store.append_event("main", "compact_complete", {"summary": "Moving to OIDC."})
    store.append_event("main", "processing_end", {})
    await asyncio.sleep(0)
    llm.release.set()
    await hook.idle()
    assert (llm.call_count, count_turns(store)) == (2, 3)
    assert "Moving to OIDC." in str(llm.call_log[1])
    assert read_summary(store)["text"] == "Second title"
    hook.detach()


async def test_a_session_deleted_while_its_title_is_written_is_no_fault(store, caplog):
    slow = ScriptedLLM([ScriptEntry("Moving house", delay_per_chunk=0.01)])
    hook = _hook(store, SummarySettings("llm", 5, ""), slow)
    store.append_event("main", "processing_end", {})
    while not slow.call_count:
        await asyncio.sleep(0)
    store.close()
    await hook.idle()
    assert not [r for r in caplog.records if r.levelname == "WARNING"]


def _save_side(store, *, parent="main", job="side-job", run=0, turn=1):
    meta = {
        "job_id": job,
        "name": "fork",
        "run": run,
        "audience": "user",
        "side_turn": turn,
        "title": "Why does bread rise?",
        "status": "done",
        "inherited_message_count": 1,
    }
    store.save_subagent(
        parent,
        "fork",
        run,
        meta,
        [
            {"role": "user", "content": "PRIVATE parent database topic"},
            {
                "role": "user",
                "content": "[Private context fork instructions] PRIVATE policy",
            },
            {"role": "user", "content": "Why does bread rise?"},
        ],
    )
    return meta


async def test_session_output_flattens_btw_metadata_into_side_title_event(store):
    provider_calls = []
    settings = SummarySettings("llm", 3, "titles-profile")
    llm = ScriptedLLM(["Bread fermentation"])

    def provider(agent, selected):
        provider_calls.append((agent, selected))
        return llm

    hook = SummaryHook(
        store,
        loop=asyncio.get_running_loop(),
        llm_for=provider,
        settings=lambda: settings,
    )
    meta = _save_side(store, parent="helper")
    output = SessionOutput("helper", store, None)
    output._record_activity("btw_result", "Side conversation finished", "", meta)
    await output.drain()
    await _settle(hook)
    assert (
        store.load_subagent_meta("helper", "fork", 0)["title"] == "Bread fermentation"
    )
    assert provider_calls == [("helper", settings)]
    assert "bread" in llm.last_user_message
    assert "PRIVATE" not in str(llm.call_log)
    assert read_summary(store) == {}
    assert count_turns(store) == 0
    hook.detach()


async def test_side_refresh_coalesces_without_overlapping_shared_provider(store):
    llm = _Gated(["Old side title", "Parent migration", "Latest side title"])
    hook = SummaryHook(
        store,
        loop=asyncio.get_running_loop(),
        llm_for=lambda *_: llm,
        settings=lambda: SummarySettings("llm", 1),
    )
    first = _save_side(store)
    store.append_event("main", "activity:btw_result", first)
    await asyncio.wait_for(llm.started.wait(), 10)
    second = _save_side(store, turn=2)
    third = _save_side(store, turn=3)
    hook.request_side("main", second)
    hook.request_side("main", third)
    hook.request_side("main", second)
    hook.request({"agent": "main", "reason": "turn", "compaction": "", "turns": 1})
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(asyncio.shield(hook._task), 0.1)
    assert store.load_subagent_meta("main", "fork", 0)["title"] == first["title"]
    llm.release.set()
    await hook.idle()
    meta = store.load_subagent_meta("main", "fork", 0)
    assert meta["title"] == "Latest side title"
    assert meta["title_at_turn"] == 3
    assert llm.max_active == 1
    assert llm.call_count == 3
    assert read_summary(store)["text"] == "Parent migration"
    assert count_turns(store) == 1
    hook.detach()


async def test_side_jobs_have_independent_keys_and_bad_results_are_ignored(store):
    llm = ScriptedLLM(["Bread fermentation", "Bread starter"])
    hook = _hook(store, SummarySettings("llm", 5), llm)
    first = _save_side(store)
    second = _save_side(store, job="second-job", run=1)
    store.append_event("main", "btw_result", first)
    store.append_event("main", "btw_result", second)
    for changes in (
        {"audience": "controller"},
        {"job_id": ""},
        {"job_id": []},
        {"name": None},
        {"name": ""},
        {"run": -1},
        {"run": True},
        {"side_turn": 0},
        {"side_turn": "1"},
    ):
        store.append_event("main", "btw_result", {**first, **changes})
    await _settle(hook)
    assert {
        store.load_subagent_meta("main", "fork", run)["title"] for run in (0, 1)
    } == {"Bread fermentation", "Bread starter"}
    assert llm.call_count == 2
    assert read_summary(store) == {}
    hook.detach()
    store.append_event("main", "btw_result", first)
    await _settle(hook)
    assert llm.call_count == 2
