"""What a resumed agent gets back beside its messages, and which files it refuses."""

import asyncio
import os
import time
from pathlib import Path

import pytest

import kohakuterrarium.session.resume.open as open_mod
from tests.helpers.sessions.older_conversations import save_checkpoint
from kohakuterrarium.core.agent.history.compact import (
    restore_compact_state_from_session,
)
from kohakuterrarium.core.compact.manager import CompactConfig, CompactManager
from kohakuterrarium.core.compact.window import note_request, record_prompt_usage
from kohakuterrarium.core.conversation.elide import ELISION_MARKER
from kohakuterrarium.core.conversation.slips import SEPARATE_SLIP, WORKING_SLIP
from kohakuterrarium.errors import SessionNotResumableError
from kohakuterrarium.session.resume.async_flow import resume_agent
from kohakuterrarium.session.resume.resume import inject_saved_state
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.creatures.queued_turns import CALL_GATE, queued_turns, user_contents
from tests.helpers.sessions.session_formats import store_whole


def test_a_call_cut_off_by_the_end_is_shown_as_interrupted(store, bare_creature):
    store.append_event("alice", "user_message", {"content": "q"})
    store.append_event("alice", "tool_call", {"call_id": "c1", "name": "bash"})
    creature = bare_creature()
    inject_saved_state(creature, store, "alice")
    assert creature._pending_resume_events == store.get_resumable_events("alice")
    last = creature._pending_resume_events[-1]
    assert (last["type"], last["call_id"], last["interrupted"]) == (
        "tool_result",
        "c1",
        True,
    )


class _Unusable:
    def apply(self):
        raise RuntimeError("cannot be applied")


@pytest.mark.parametrize("options", [None, "native_tool_options", "tool_options"])
def test_triggers_come_back_even_when_options_cannot(store, bare_creature, options):
    store.save_state("alice", triggers=[{"name": "t1"}])
    creature = bare_creature()
    if options is not None:
        setattr(creature, options, _Unusable())
    inject_saved_state(creature, store, "alice")
    assert creature._pending_resume_triggers == [{"name": "t1"}]


def test_native_tool_options_of_an_older_session_come_back(store, bare_creature):
    options = {"some_flag": True}
    store.save_state("alice", scratchpad={"__native_tool_options__": options})
    creature = bare_creature()
    inject_saved_state(creature, store, "alice")
    assert "some_flag" in str(
        creature.session.scratchpad.get("__native_tool_options__")
    )


def _two_tool_rounds(first_result):
    messages = []
    for turn, result in enumerate((first_result, "small"), 1):
        function = {"name": "read", "arguments": '{"path": "big.py"}'}
        metadata = {"turn_index": turn, "branch_id": 1}
        messages += [
            {"role": "user", "content": f"q{turn}", "metadata": metadata},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{"id": f"c{turn}", "function": function}],
            },
            {"role": "tool", "tool_call_id": f"c{turn}", "content": result},
            {"role": "assistant", "content": "done"},
        ]
    return messages


@pytest.mark.parametrize("saved_as", ["snapshot", "checkpoint"])
@pytest.mark.parametrize("crowded", [False, True])
def test_only_a_crowded_context_loses_its_older_tool_results(
    store, bare_creature, saved_as, crowded
):
    messages = _two_tool_rounds("y" * 1_000_000 if crowded else "first")
    compacted_at = time.time()
    if saved_as == "snapshot":
        store.save_conversation("alice", messages)
    else:
        for turn in (1, 2):
            above = [(1, 1)][: turn - 1]
            store.append_event(
                "alice",
                "user_message",
                {"content": f"q{turn}"},
                turn_index=turn,
                branch_id=1,
                parent_branch_path=above,
            )
        save_checkpoint(
            store,
            "alice",
            messages,
            branch={"turn_index": 2, "branch_id": 1, "parent_branch_path": [[1, 1]]},
            watermark=2,
            compact_state={"compact_count": 2, "last_compact_time": compacted_at},
        )
    compact = CompactManager(CompactConfig(max_tokens=2000, cooldown_seconds=30))
    creature = bare_creature(compact, elide=True)
    compact._agent = creature
    inject_saved_state(creature, store, "alice")
    results = [m["content"] for m in creature.messages if m["role"] == "tool"]
    assert results[1] == "small"
    assert (ELISION_MARKER in results[0]) is crowded
    assert crowded or results[0] == "first"
    if saved_as == "checkpoint":
        restore_compact_state_from_session(compact, store, "alice")
        host = compact._controller = creature.controller
        note_request(host)
        reply = host.conversation.append("assistant", "")
        record_prompt_usage(host, reply, {"prompt_tokens": 2000})
        assert not compact.should_compact(), "the pause between two goes on"
        compact.config.cooldown_seconds = 0
        assert compact.should_compact()


@pytest.mark.parametrize("mode", ["cli", "not-a-mode"])
def test_an_io_mode_that_cannot_be_built_here_is_refused(saved, mode):
    with pytest.raises(ValueError, match=mode):
        resume_agent(saved(), io_mode=mode, llm=ScriptedLLM(["OK"]))


@pytest.fixture
def saved(tmp_path):
    """Write a session of the creature ``resumee`` with the given metadata."""
    config = tmp_path / "creature"
    config.mkdir()
    (config / "config.yaml").write_text(
        "name: resumee\nsystem_prompt: test\ncontroller: {tool_format: bracket}\n"
        "input: {type: none}\noutput: {type: none}\n"
    )

    def write(**changed):
        path = tmp_path / "sess.kohakutr"
        store = SessionStore(path)
        store.init_meta("s", "agent", str(config), str(tmp_path), ["resumee"])
        for key, value in changed.items():
            store.meta[key] = value
        store.save_conversation("resumee", [{"role": "user", "content": "earlier"}])
        store.close()
        return path

    return write


def test_a_creature_goes_on_under_its_saved_name(saved):
    async def talk(agent):
        async with agent:
            assert (await agent.run("again")).ok
            assert agent.trigger_manager.host_agent_name == agent.config.name

    agent, store = resume_agent(
        saved(agents=["saved-name"], config_type=None), llm=ScriptedLLM(["OK"])
    )
    try:
        asyncio.run(talk(agent))
        assert agent.config.name == "saved-name"
        assert {key.decode().split(":")[0] for key in store.events.keys()} == {
            "saved-name"
        }
    finally:
        store.close()


@pytest.mark.parametrize(
    "changed, says",
    [
        ({"config_path": ""}, "no config_path"),
        ({"config_type": "terrarium"}, "terrarium"),
    ],
)
def test_a_refused_resume_leaves_the_file_to_the_next_writer(saved, changed, says):
    path = saved(**changed)
    # The kept traceback holds the store, so only closing it frees the file.
    with pytest.raises(ValueError, match=says) as refused:
        resume_agent(path, llm=ScriptedLLM(["OK"]))
    SessionStore(path, writer_lock=True).close()
    assert refused.tb is not None


def test_the_agent_works_in_the_saved_folder_or_a_replacement(saved, tmp_path):
    folder = tmp_path / "work"
    folder.mkdir()
    path, here = saved(pwd=str(folder)), os.getcwd()
    agent, store = resume_agent(path, llm=ScriptedLLM(["OK"]))
    store.close()
    assert Path(agent.executor._working_dir) == folder.resolve()
    folder.rmdir()
    before = path.read_bytes()
    with pytest.raises(SessionNotResumableError, match="replacement directory"):
        resume_agent(path, llm=ScriptedLLM(["OK"]))
    assert path.read_bytes() == before
    agent, store = resume_agent(
        path, pwd_override=str(tmp_path), llm=ScriptedLLM(["OK"])
    )
    store.close()
    assert Path(agent.executor._working_dir) == tmp_path.resolve()
    assert os.getcwd() == here


async def test_a_model_resumed_in_another_folder_hears_of_it_once(saved, tmp_path):
    path, other = saved(), tmp_path / "other"
    other.mkdir()
    with (tmp_path / "creature" / "config.yaml").open("a") as config:
        config.write("tools: [read]\n")
    prompts = []
    for folder in (tmp_path, other, other):
        llm = ScriptedLLM(["ok"])
        agent, store = resume_agent(path, str(folder), llm=llm)
        try:
            async with agent:
                assert (await agent.run("again")).ok
        finally:
            store.close()
        told = [str(message["content"]) for message in llm.call_log[-1]]
        prompts.append(told[0])
        now = f"Working folder: {folder.as_posix()}."
        assert len([text for text in told if now in text]) == 1
    assert len(set(prompts)) == 1, "the provider has kept the first one"


def test_a_file_that_cannot_be_converted_is_named(saved, monkeypatch):
    def fails(path, **kwargs):
        raise ValueError("disk full")

    path = saved(config_type="terrarium")
    monkeypatch.setattr(open_mod, "ensure_latest_version", fails)
    with pytest.raises(RuntimeError) as refused:
        open_mod.open_store_with_migration(path)
    assert str(path) in str(refused.value) and "disk full" in str(refused.value)
    assert open_mod.detect_session_type(path) == "terrarium"


def _with_key(value, old, new):
    """``value`` with every dictionary key ``old`` renamed to ``new``."""
    if isinstance(value, dict):
        return {
            new if key == old else key: _with_key(item, old, new)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_with_key(item, old, new) for item in value]
    return value


class TestResumedMessageSlips:
    """What a resumed agent shows the model for messages folded while working."""

    WORKING_VIEW = (
        f"{WORKING_SLIP}\n{SEPARATE_SLIP}\n[Message 1]\n\nTASK B\n\n"
        "[Message 2]\n\nTASK C"
    )

    async def _record(self, tmp_path):
        """Fold two messages into a turn, close the session, return the last request."""
        folder = tmp_path / "creature"
        folder.mkdir()
        (folder / "config.yaml").write_text(
            "name: queued\ninput:\n  type: none\noutput:\n  type: none\n"
            "system_prompt: Test queued messages.\ntool_format: bracket\n",
            encoding="utf-8",
        )
        path = tmp_path / "notes.kohakutr"
        store = SessionStore(path)
        store.init_meta(
            session_id="notes",
            config_type="agent",
            config_path=str(folder),
            pwd=str(tmp_path),
            agents=["queued"],
        )
        try:
            async with queued_turns(
                tmp_path, [CALL_GATE, "done", "after"], store=store
            ) as turns:
                await turns.start("TASK A")
                turns.send("TASK B", "TASK C")
                turns.gate.release.set()
                await turns.settle()
                return path, turns.llm.call_log[-1]
        finally:
            store.close()

    async def _next_request(self, path):
        llm = ScriptedLLM(["more"])
        agent, store = resume_agent(path, llm=llm)
        try:
            await agent.start()
            await agent.run("NEXT")
            return llm.call_log[0]
        finally:
            await agent.stop()
            store.close()

    async def test_snapshot_restores_the_exact_text_the_model_had(self, tmp_path):
        path, before = await self._record(tmp_path)
        after = await self._next_request(path)
        folded = next(
            content
            for content in user_contents(before)
            if isinstance(content, str) and content.startswith(WORKING_SLIP)
        )
        assert folded.startswith(self.WORKING_VIEW)
        assert folded.count(WORKING_SLIP) == 1
        assert after[: len(before)] == before
        assert user_contents(after)[-1].endswith("NEXT")

    def _save_with_the_old_key(self, path):
        store_whole(path, 3, lambda saved: _with_key(saved, "slips", "model_notes"))
        store = SessionStore(path, read_only=True)
        try:
            saved = [
                store.conversation.raw["queued"],
                store.state["queued:branch_snapshots"],
            ]
            assert all("'model_notes'" in repr(item) for item in saved)
            assert "'slips'" not in repr(saved)
        finally:
            store.close()

    async def test_a_session_saved_with_the_old_key_reads_the_same(self, tmp_path):
        path, before = await self._record(tmp_path)
        self._save_with_the_old_key(path)
        after = await self._next_request(path)
        assert after[1 : len(before)] == before[1:]

        path = Path(f"{path}-v4").rename(tmp_path / "again.kohakutr")
        self._save_with_the_old_key(path)
        llm = ScriptedLLM(["again"])
        agent, store = resume_agent(path, llm=llm)
        try:
            await agent.start()
            view = {1: 1, 2: 1}
            await agent.regenerate_last_response(turn_index=2, branch_view=view)
            assert llm.call_log[0] == after
        finally:
            await agent.stop()
            store.close()

    async def test_event_replay_restores_the_exact_text_the_model_had(self, tmp_path):
        path, _ = await self._record(tmp_path)
        store = SessionStore(path)
        try:
            store.lines.remove("queued")
        finally:
            store.close()
        after = user_contents(await self._next_request(path))
        assert "TASK A" in after and self.WORKING_VIEW in after
        assert repr(after).count(WORKING_SLIP) == 1
