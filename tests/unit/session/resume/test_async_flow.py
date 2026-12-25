"""Async resume must recover interrupted output without scanning on the loop."""

import asyncio
import gc
import threading
import weakref
from concurrent.futures import Future

import pytest

from kohakuterrarium.session.resume import async_flow as resume_async
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.session.resume.async_flow import resume_agent_async
from kohakuterrarium.session.resume.images import (
    MissingResumeImagesError,
    MissingResumeImagesWarning,
)
from kohakuterrarium.session.resume.resume import resume_agent
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM


def _interrupted_session(tmp_path):
    config = tmp_path / "creature"
    config.mkdir()
    (config / "config.yaml").write_text(
        "name: resumee\n"
        "controller: {tool_format: bracket, include_tools_in_prompt: false, "
        "include_hints_in_prompt: false}\n"
        "system_prompt: test\ninput: {type: none}\noutput: {type: stdout}\n"
    )
    path = tmp_path / "interrupted.kohakutr"
    store = SessionStore(str(path))
    try:
        store.init_meta("test", "agent", str(config), str(tmp_path), ["resumee"])
        store.append_event(
            "resumee",
            "user_message",
            {"content": "hello"},
            turn_index=1,
            branch_id=1,
            parent_branch_path=[],
        )
        store.save_conversation("resumee", [{"role": "user", "content": "hello"}])
        store.state["resumee:open_text"] = "interrupted response"
    finally:
        store.close(update_status=False)
    return path


async def test_recovery_scans_off_loop_and_persists_text_once(tmp_path, monkeypatch):
    path = _interrupted_session(tmp_path)
    loop_thread = threading.get_ident()
    scans = []
    original = SessionStore.get_events

    def observed_get_events(self, *args, **kwargs):
        scans.append(threading.get_ident())
        return original(self, *args, **kwargs)

    monkeypatch.setattr(SessionStore, "get_events", observed_get_events)
    for _ in range(2):
        agent, store = await resume_agent_async(path, llm=ScriptedLLM(["unused"]))
        try:
            await agent._session_output.drain()
            events = await store.run(store.get_events, "resumee")
            chunks = [event for event in events if event["type"] == "text_chunk"]
            assert len(chunks) == 1
            assert chunks[0]["content"] == "interrupted response"
            assert chunks[0]["turn_index"] == 1
            assert chunks[0]["branch_id"] == 1
            assert await store.run(store.state.get, "resumee:open_text") == ""
        finally:
            await asyncio.to_thread(store.close, update_status=False)
    assert scans
    assert loop_thread not in scans


async def test_cancelled_recovery_releases_writer_and_retains_text(
    tmp_path, monkeypatch
):
    path = _interrupted_session(tmp_path)
    loop = asyncio.get_running_loop()
    loop_thread = threading.get_ident()
    recovery_started = asyncio.Event()
    release = threading.Event()
    original = SessionStore.iter_events_reversed

    def gated_lookup(self, *args, **kwargs):
        if threading.get_ident() != loop_thread:
            loop.call_soon_threadsafe(recovery_started.set)
            assert release.wait(30), "recovery was not released"
        return original(self, *args, **kwargs)

    monkeypatch.setattr(SessionStore, "iter_events_reversed", gated_lookup)
    task = asyncio.create_task(resume_agent_async(path, llm=ScriptedLLM(["unused"])))
    cancel_requested = False
    try:
        await asyncio.wait_for(recovery_started.wait(), timeout=30)
        task.cancel()
        cancel_requested = True
        await asyncio.sleep(0)
    finally:
        release.set()
        if task.done() and not task.cancelled() and task.exception() is None:
            _, store = task.result()
            await asyncio.to_thread(store.close, update_status=False)
        else:
            if not cancel_requested:
                task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
    monkeypatch.setattr(SessionStore, "iter_events_reversed", original)
    agent, store = await resume_agent_async(path, llm=ScriptedLLM(["unused"]))
    try:
        await agent._session_output.drain()
        events = await store.run(store.get_events, "resumee")
        assert [e["content"] for e in events if e["type"] == "text_chunk"] == [
            "interrupted response"
        ]
    finally:
        await asyncio.to_thread(store.close, update_status=False)


@pytest.mark.parametrize("cancel_twice", [False, True])
async def test_cancel_between_recovery_append_and_slot_clear_does_not_duplicate(
    tmp_path, monkeypatch, cancel_twice
):
    path = _interrupted_session(tmp_path)
    loop = asyncio.get_running_loop()
    append_queued = asyncio.Event()
    close_started = asyncio.Event()
    release = threading.Event()
    submit = SessionStore.submit
    shutdown = SessionStore._shutdown_affinity

    def gated_submit(self, fn, *args, **kwargs):
        future = submit(self, fn, *args, **kwargs)
        # The output queues the write inside a call that says how soon it is saved.
        write = getattr(fn, "args", (fn,))[-1]
        if write == self.append_event and args[1] == "text_chunk":
            loop.call_soon_threadsafe(append_queued.set)
            assert release.wait(30), "recovery append was not released"
        return future

    def observed_shutdown(self):
        if self._closed:
            loop.call_soon_threadsafe(close_started.set)
        shutdown(self)

    monkeypatch.setattr(SessionStore, "submit", gated_submit)
    monkeypatch.setattr(SessionStore, "_shutdown_affinity", observed_shutdown)
    task = asyncio.create_task(resume_agent_async(path, llm=ScriptedLLM(["unused"])))
    try:
        await asyncio.wait_for(append_queued.wait(), timeout=30)
        task.cancel()
        await asyncio.sleep(0)
        if cancel_twice:
            task.cancel()
            await asyncio.sleep(0)
        # On a broken implementation close marks the store closed before
        # attachment can submit the recovery-slot clear. A safe cancellation
        # waits for attachment; give the old close path time to enter its gate.
        try:
            await asyncio.wait_for(close_started.wait(), timeout=0.2)
        except asyncio.TimeoutError:
            pass
    finally:
        release.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    monkeypatch.setattr(SessionStore, "submit", submit)
    monkeypatch.setattr(SessionStore, "_shutdown_affinity", shutdown)
    check = SessionStore(path)
    try:
        assert check.state.get("resumee:open_text") == ""
        assert [
            e["content"]
            for e in check.get_events("resumee")
            if e["type"] == "text_chunk"
        ] == ["interrupted response"]
    finally:
        check.close(update_status=False)
    agent, store = await resume_agent_async(path, llm=ScriptedLLM(["unused"]))
    try:
        await agent._session_output.drain()
        events = await store.run(store.get_events, "resumee")
        assert [e["content"] for e in events if e["type"] == "text_chunk"] == [
            "interrupted response"
        ]
    finally:
        await asyncio.to_thread(store.close, update_status=False)


@pytest.mark.parametrize("cancel_twice", [False, True])
async def test_cancelled_open_closes_unclaimed_vaults(
    tmp_path, monkeypatch, cancel_twice
):
    path = _interrupted_session(tmp_path)
    loop = asyncio.get_running_loop()
    entered = asyncio.Event()
    release = threading.Event()
    returned = threading.Event()
    references = []
    pipelines = []
    opener = resume_async._open_store_with_migration

    def gated_open(*args, **kwargs):
        store = opener(*args, **kwargs)
        references.append(weakref.ref(store.events))
        pipelines.append(store._flush)
        loop.call_soon_threadsafe(entered.set)
        assert release.wait(30)
        returned.set()
        return store

    monkeypatch.setattr(resume_async, "_open_store_with_migration", gated_open)
    task = asyncio.create_task(resume_agent_async(path, llm=ScriptedLLM(["unused"])))
    try:
        await asyncio.wait_for(entered.wait(), timeout=30)
        task.cancel()
        await asyncio.sleep(0)
        if cancel_twice:
            task.cancel()
            await asyncio.sleep(0)
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert returned.is_set()
        gc.collect()
        assert all(ref() is None or ref()._closed for ref in references)
        assert all(p._closed and p._timer is None for p in pipelines)
    finally:
        release.set()
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        for ref in references:
            vault = ref()
            if vault is not None:
                await asyncio.to_thread(vault.close)


def _turn(agent):
    """One more turn on the resumed agent; what its model was sent."""

    async def drive():
        async with agent:
            assert (await agent.run("again", timeout=20)).ok
        return [m["content"] for m in agent.llm.call_log[-1] if m["role"] != "system"]

    return drive()


def test_blocking_resume_works_without_a_running_loop(tmp_path):
    path = _interrupted_session(tmp_path)
    agent, store = resume_agent(path, llm=ScriptedLLM(["reply"]))
    try:
        assert asyncio.run(_turn(agent))[-1] == "again"
    finally:
        store.close()


async def test_blocking_resume_works_inside_a_running_loop(tmp_path, monkeypatch):
    heard = []

    class Listener(BasePlugin):
        name = "listener"

        async def on_session_attach(self):
            heard.append(asyncio.get_running_loop())

    build = resume_async._rebuild_resumed_agent

    def with_listener(*args, **kwargs):
        agent, name = build(*args, **kwargs)
        agent.plugins.register(Listener())
        return agent, name

    monkeypatch.setattr(resume_async, "_rebuild_resumed_agent", with_listener)
    path = _interrupted_session(tmp_path)
    agent, store = resume_agent(path, llm=ScriptedLLM(["reply"]))
    try:
        await agent._session_attach_notice
        assert heard == [asyncio.get_running_loop()]
        assert (await _turn(agent))[-1] == "again"
    finally:
        store.close()


def test_blocking_resume_applies_the_missing_image_policy(tmp_path):
    path = _interrupted_session(tmp_path)
    store = SessionStore(str(path))
    gone = {"type": "image_url", "image_url": {"url": (tmp_path / "no.png").as_uri()}}
    try:
        store.append_event(
            "resumee",
            "user_message",
            {"content": [gone]},
            turn_index=2,
            branch_id=1,
            parent_branch_path=[(1, 1)],
        )
        for kind in ("processing_start", "processing_end"):
            store.append_event("resumee", kind, {}, turn_index=2, branch_id=1)
        store.save_conversation("resumee", [{"role": "user", "content": [gone]}])
    finally:
        store.close(update_status=False)
    with pytest.raises(MissingResumeImagesError):
        resume_agent(path, llm=ScriptedLLM(["x"]), missing_images="error")
    with pytest.warns(MissingResumeImagesWarning):
        _, store = resume_agent(path, llm=ScriptedLLM(["x"]))
    store.close()


def test_interrupted_blocking_resume_releases_the_session(tmp_path, monkeypatch):
    path = _interrupted_session(tmp_path)
    result, calls = Future.result, []

    def interrupted_once(self, timeout=None):
        if threading.current_thread() is threading.main_thread() and not calls:
            calls.append(self)
            raise KeyboardInterrupt
        return result(self, timeout)

    monkeypatch.setattr(Future, "result", interrupted_once)
    with pytest.raises(KeyboardInterrupt):
        resume_agent(path, llm=ScriptedLLM(["x"]))
    assert calls
    SessionStore(str(path), writer_lock=True).close(update_status=False)
