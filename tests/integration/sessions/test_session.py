"""Integration test for the ``session/`` package.

This is the comprehensive USAGE EXAMPLE of session persistence. Each
method runs a COMPLETE workflow end-to-end — never a granular
per-method check. The seam is the LLM only: a ``ScriptedLLM`` is
injected via both bootstrap entry points; everything else (the real
``SessionStore`` writing real ``.kohakutr`` files, a real ``Agent``
attached to it via ``attach_session_store``, the real ``resume_agent``
path, ``HistoryIndex`` over a deterministic embedder, copy-on-fork,
v1→v2 migration) is the production collaborator.

The workflows mirror how the codebase actually drives session:
``studio/sessions/lifecycle.py`` builds a ``SessionStore``, calls
``init_meta``, then ``agent.attach_session_store(store)``; the agent's
``SessionOutput`` sink records every turn; ``session/resume/resume.py`` rebuilds
the agent from the ``config_path`` in meta and re-injects state;
``studio/sessions/search/search.py`` indexes events and searches.
"""

import asyncio
import copy
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest
from kohakuvault import KVault

from kohakuterrarium.bootstrap import agent_init as _agent_init
from kohakuterrarium.bootstrap import llm as _bootstrap_llm
from kohakuterrarium.core.known_files.handover import task_note
from kohakuterrarium.core.known_files.record import keep_known_files
from kohakuterrarium.errors import RendererUnavailable
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.events import (
    create_tool_complete_event,
    TriggerEvent,
    create_user_input_event,
)
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.llm.message import ImagePart, TextPart
from kohakuterrarium.session.errors import (
    AlreadyAttachedError,
    ForkNotStableError,
    NotAttachedError,
)
from kohakuterrarium.session.history import replay as _history_mod
from kohakuterrarium.session.migrations import (
    discover_versions,
    ensure_latest_version,
    migrate,
    migration_marker,
    path_for_version,
)
from kohakuterrarium.session.pearls.deletion import delete_saved_pearl
from kohakuterrarium.session.pearls.read import (
    find_version,
    list_pearls,
    version_content,
)
from kohakuterrarium.session.pearls.record import new_version, publish_version
from kohakuterrarium.session.resume import branch as _resume_branch_mod
from kohakuterrarium.session.resume import resume as _resume_mod
from kohakuterrarium.session.session import Session
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.skills.registry import SCRATCHPAD_ENABLED_KEY
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.builtins.kt_ui.inline_state import block_ids
from kohakuterrarium.builtins.outputs.none import NoneOutput
from kohakuterrarium.session.conversation import message_history as _message_history_mod
from kohakuterrarium.session.conversation.continuation import (
    persist_branch_view,
    selected_branch_view,
)
from kohakuterrarium.core.conversation.pinned import pin_message, unpin_message
from kohakuterrarium.core.conversation.pinned import state_key as pinned_state_key
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.modules.trigger.timer import TimerTrigger
from kohakuterrarium.session.attach.service import get_attach_state
from kohakuterrarium.session.history.inbound import as_shown
from kohakuterrarium.session.history.raw import UserMessageSelector
from kohakuterrarium.session.history.records import (
    history_detail,
    history_page,
)
from kohakuterrarium.session.history.replay import (
    collect_branch_metadata,
    collect_user_groups,
    normalize_resumable_events,
    replay_conversation,
)
from kohakuterrarium.session.search.async_search import live_history_for_store
from kohakuterrarium.session.search.beside import history_beside
from kohakuterrarium.session.search.index import HistoryIndex
from kohakuterrarium.session.search.models.embedding import BaseEmbedder
from kohakuterrarium.session.search.rebuild import rebuild_history_index
from kohakuterrarium.session.search.results import HistoryFilter
from kohakuterrarium.session.occupancy.gate import try_fast
from kohakuterrarium.session.output.output import SessionOutput
from kohakuterrarium.session.readonly.candidate import read_metadata_candidate
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.resume.async_flow import resume_agent_async
from kohakuterrarium.session.resume.resume import detect_session_type, resume_agent
from kohakuterrarium.session.store.events import branch_index as _branch_index_mod
from kohakuterrarium.studio.node.attach.event_stream import StreamOutput
from kohakuterrarium.studio.node.attach.widget_frames import handle_widget_frame
from kohakuterrarium.studio.persistence.session_index.reconcile import (
    read_entry_from_disk,
)
from kohakuterrarium.studio.persistence.viewer.paths import all_session_files
from kohakuterrarium.modules.output.widgets.service import WidgetMessage
from kohakuterrarium.session.store.lifecycle.version import (
    FORMAT_VERSION,
    detect_format_version,
)
from kohakuterrarium.session.store.records.resume_point import POINT_KEY
from kohakuterrarium.session.store.records.conversation.snapshot import (
    SavedConversations,
)

pytestmark = pytest.mark.timeout(60)


# ── deterministic collaborators ──────────────────────────────────


INLINE_BLOCK = '<ui><state tip={10}/><slider bind="tip" min={0} max={30}/></ui>'


class _HashEmbedder(BaseEmbedder):
    """Deterministic embedder: a stable hashed bag-of-words vector.

    Real ``Model2VecEmbedder`` needs a downloaded model; this stand-in
    is fully deterministic so a vector search asserts an EXACT hit.
    Identical text maps to an identical vector, so an exact-phrase
    query is its own nearest neighbour.
    """

    dimensions = 64

    def encode(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dimensions), dtype=np.float32)
        for row, text in enumerate(texts):
            for token in text.lower().split():
                idx = hashlib.sha256(token.encode()).digest()[0] % self.dimensions
                out[row, idx] += 1.0
            norm = float(np.linalg.norm(out[row]))
            if norm > 0:
                out[row] /= norm
        return out


class _EchoTool(BaseTool):
    """A direct tool the scripted LLM can call to produce tool events."""

    @property
    def tool_name(self) -> str:
        return "echo"

    @property
    def description(self) -> str:
        return "echo a message back"

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args, **kwargs) -> ToolResult:
        # The bracket parser maps a tool block's body onto ``content``.
        return ToolResult(output=f"echoed: {args.get('content', '')}")


class _GatedBackgroundEcho(_EchoTool):
    """Hold a background echo until the test releases its result."""

    def __init__(self):
        super().__init__()
        self.release = asyncio.Event()

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.BACKGROUND

    async def _execute(self, args, **kwargs) -> ToolResult:
        await self.release.wait()
        return await super()._execute(args, **kwargs)


class _NativeEchoLLM(ScriptedLLM):
    """Emit one settled native echo call before the final response."""

    def __init__(self):
        super().__init__(["", "tool completed"])
        self.last_tool_calls = []

    async def chat(self, messages, **kwargs):
        async for chunk in super().chat(messages, **kwargs):
            yield chunk
        self.last_tool_calls = (
            [NativeToolCall("echo-1", "echo", '{"content":"retained result"}')]
            if self.call_count == 1
            else []
        )


class _LongTurnLLM(ScriptedLLM):
    """Call the echo tool every round; report a full window at one of them."""

    def __init__(self, crowded_round: int):
        super().__init__(["unused"])
        self.last_tool_calls = []
        self.crowded_round = crowded_round

    async def chat(self, messages, **kwargs):
        self.call_count += 1
        round_no = self.call_count
        crowded = round_no == self.crowded_round
        self.last_usage = {"prompt_tokens": 9_000 if crowded else 100}
        self.last_tool_calls = [NativeToolCall(f"c{round_no}", "echo", "{}")]
        yield f"step {round_no}"


class _StallingEcho(_EchoTool):
    """Answers until its last call, which never returns."""

    def __init__(self, stall_at: int):
        super().__init__()
        self.remaining = stall_at
        self.stalled = asyncio.Event()

    async def _execute(self, args, **kwargs) -> ToolResult:
        self.remaining -= 1
        if not self.remaining:
            self.stalled.set()
            await asyncio.Event().wait()
        return ToolResult(output="x " * 200)


# ── shared fixtures ──────────────────────────────────────────────


@pytest.fixture
def patched_llm(monkeypatch):
    """Inject a ScriptedLLM into BOTH bootstrap entry points.

    ``Agent.from_path`` / ``Agent(...)`` build the provider via
    ``bootstrap.llm.create_llm_provider``; the controller side imports
    it through ``bootstrap.agent_init``. Both must be patched or a
    resumed agent reaches for a real provider.
    """

    holder: dict[str, list] = {"script": ["OK"]}

    def _fake_create(config, llm=None):
        return ScriptedLLM(holder["script"])

    monkeypatch.setattr(_bootstrap_llm, "create_llm_provider", _fake_create)
    monkeypatch.setattr(_agent_init, "create_llm_provider", _fake_create)
    return holder


CHILD = "tests.helpers.sessions.live_store_stress_child"


_PIN_PIXEL = "data:image/png;base64,iVBORw0KGgo="


def _write_agent_config(
    config_dir, name: str = "scribe", *, tool_format: str = "bracket"
) -> str:
    """Write a minimal but complete creature config dir. Returns the path."""
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "config.yaml").write_text(
        f"name: {name}\n"
        "controller:\n"
        f"  tool_format: {tool_format}\n"
        "  include_tools_in_prompt: false\n"
        "  include_hints_in_prompt: false\n"
        "system_prompt: |\n"
        "  You are a test scribe.\n"
        "input:\n"
        "  type: none\n"
        "output:\n"
        "  type: stdout\n"
    )
    return str(config_dir)


def _install_kt_skill(name: str) -> None:
    """Add a user skill under the root that every discovery setting keeps."""
    folder = Path.home() / ".kohakuterrarium/skills" / name
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {name}\n---\nbody", encoding="utf-8"
    )


def _new_store(path, *, config_path: str, agents: list[str]) -> SessionStore:
    """Create + init a store the way ``studio/sessions/lifecycle.py`` does."""
    store = SessionStore(str(path))
    store.init_meta(
        session_id=path.stem,
        config_type="agent",
        config_path=config_path,
        pwd=str(path.parent),
        agents=agents,
    )
    return store


async def _answer_a_tool_turn_again(path, tool_format):
    """Regenerate a turn others or tools spoke in, go on, and resume what was saved.

    The session is then saved the way a wrong branch label left it, first with
    every message in place and then without the turns that a resume had dropped.
    """

    def plain(agent):
        messages = agent.controller.conversation.to_messages()
        return [(m["role"], m["content"]) for m in messages]

    async def reopen(*script):
        return await resume_agent_async(
            path,
            llm=ScriptedLLM([*script, "unused"]),
            input_module=NoneInput(),
            output_module=NoneOutput(),
        )

    async def saved(change=None):
        """What a resume reads, after ``change`` was made to the last checkpoint."""
        if change is not None:
            store = SessionStore(path)
            try:
                conversations = SavedConversations.of(store, "plain")
                change(conversations.records[-1])
                conversations.write(store, "plain")
            finally:
                store.close(update_status=False)
        agent, store = await reopen()
        await agent.stop()
        store.close(update_status=False)
        return plain(agent)

    by_tool = tool_format == "bracket"
    first = "[/echo]looked up[echo/]" if by_tool else "early"
    agent, store = await reopen(
        first, "first try", "aside", "older try", "second try", "the end"
    )
    try:
        agent.add_tool(_EchoTool())
        await agent.start()
        await agent.run("the question")
        if not by_tool:
            await agent.inject_event(
                TriggerEvent(type="creature_output", content="a note")
            )
        turn = agent._turn_index
        # The turn is retried once it is an older one, and then as the newest.
        await agent.run("an aside")
        await agent.regenerate_last_response(turn_index=turn)
        assert plain(agent)[-1][1] == "older try"
        assert "an aside" not in [text for _, text in plain(agent)]
        await agent.regenerate_last_response()
        assert (await agent.run("go on")).text == "the end"
        spoken = plain(agent)
        events = store.get_events("plain")
        told = [m["content"] for m in replay_conversation(events)]
        if not by_tool:
            index = HistoryIndex(str(store.path), store=store)
            try:
                index.index_events("plain", events)
                assert len(index.search("early", agent="plain")) == 1
            finally:
                index.close()
    finally:
        await agent.stop()
        store.close(update_status=False)
    tail = ["the question", "second try", "go on", "the end"]
    if not by_tool:
        tail[1:1] = ["early", "[creature_output] a note"]
    assert [text for _, text in spoken][-len(tail) :] == tail
    # The log alone tells the same, whichever answers were given again.
    assert told[-len(tail) :] == tail
    assert await saved() == spoken

    results = {
        "role": "user",
        "content": "what the tool found",
        "metadata": {"kind": "tool_results", "turn_index": turn, "branch_id": 3},
    }

    def question_on_the_old_branch(record):
        assert record["path"][-2:] == [[turn, 3], [turn + 1, 2]]
        messages = record["messages"]
        question = next(m for m in messages if m["content"] == "the question")
        question["metadata"]["branch_id"] = 1
        if by_tool:
            messages.insert(messages.index(question) + 1, results)

    def without_the_turns(record):
        texts = [message["content"] for message in record["messages"]]
        del record["messages"][texts.index("the question") :]

    kept = [text for _, text in await saved(question_on_the_old_branch)]
    if by_tool:
        tail.insert(1, "what the tool found")
    assert kept[-len(tail) :] == tail
    # The log has the turns when the checkpoint does not.
    told = [text for _, text in await saved(without_the_turns)]
    said = ["the question", "second try", "go on", "the end"]
    assert [text for text in told if text in said] == said


class TestSessionIntegration:
    """Each method = one full session workflow, start to finish."""

    async def test_run_record_close_reopen_resume(
        self, patched_llm, tmp_path, monkeypatch
    ):
        """The canonical session integration workflow.

        init store → real Agent attaches it → run chat turns that write
        events / record turns / scratchpad / compact state → close →
        reopen → resume_agent rebuilds → assert the resumed conversation
        equals the recorded turns, scratchpad restored, compact restored.
        """
        config_dir = tmp_path / "creature"
        config_path = _write_agent_config(config_dir, name="scribe")
        session_path = tmp_path / "scribe.kohakutr.v2"

        # ---- phase 1: a live agent runs turns against a real store ----
        store = _new_store(session_path, config_path=config_path, agents=["scribe"])
        (tmp_path / "drafts").mkdir()
        (tmp_path / "drafts" / "ode.md").write_text("x", encoding="utf-8")
        patched_llm["script"] = [
            f"Hello, I am the scribe.\n\n{INLINE_BLOCK}",
            "[/echo]persisted[echo/]",
            "The echo tool ran and I recorded it.",
        ]
        external = Path.home() / ".claude/skills/previous-source"
        external.mkdir(parents=True)
        (external / "SKILL.md").write_text(
            "---\nname: previous-source\ndescription: example\n---\nbody",
            encoding="utf-8",
        )
        for name in ("muted", "tuned"):
            _install_kt_skill(name)
        agent = Agent.from_path(config_path, pwd=str(tmp_path))
        assert "previous-source" in agent.skills.names()
        assert "`previous-source`" in agent.get_system_prompt()
        echo = _EchoTool()
        agent.registry.register_tool(echo)
        agent.executor.register_tool(echo)
        agent.attach_session_store(store)
        # What a compaction is about to leave out of the conversation.
        agent.known_files.load([[str(tmp_path / "drafts" / "ode.md"), True]])
        keep_known_files(agent)
        await agent.start()
        try:
            pin_message(
                agent,
                "persona",
                "user",
                [TextPart(text="PINNED-PERSONA"), ImagePart(url=_PIN_PIXEL)],
            )
            await agent._process_event(create_user_input_event("introduce yourself"))
            await agent._process_event(create_user_input_event("use the echo tool"))
            # Drive the SessionOutput activity surface the runtime uses:
            # notify_activity → on_activity_with_metadata → _record_activity
            # dispatch table. Each call must land as a typed event row.
            # Emitted between turns so the next turn's on_processing_end
            # writes a fresh conversation snapshot covering them.
            router = agent.output_router
            router.notify_activity(
                "token_usage",
                "[scribe] usage",
                metadata={
                    "prompt_tokens": 120,
                    "completion_tokens": 45,
                    "total_tokens": 165,
                    "cached_tokens": 30,
                    "reasoning_tokens": 18,
                    "cost_usd": 0.0021,
                    "covered_usd": 0.0021,
                    "covered_tokens": 165,
                },
            )
            router.notify_activity(
                "turn_token_usage",
                "[scribe] turn",
                metadata={
                    "turn_index": 2,
                    "prompt_tokens": 80,
                    "completion_tokens": 20,
                    "cached_tokens": 10,
                    "total_tokens": 100,
                    "reasoning_tokens": 7,
                    "cost_usd": 0.0021,
                },
            )
            router.notify_activity(
                "subagent_start",
                "[research] dig into auth",
                metadata={"task": "dig into auth", "job_id": "sa-1"},
            )
            router.notify_activity(
                "subagent_done",
                "[research] found it",
                metadata={
                    "job_id": "sa-1",
                    "subagent": "research",
                    "result": "auth uses JWT",
                    "turns": 2,
                    "tools_used": ["grep"],
                    "prompt_tokens": 10,
                    "completion_tokens": 5,
                },
            )
            router.notify_activity(
                "scratchpad_write",
                "[scribe] project",
                metadata={"key": "project", "action": "set", "size_bytes": 9},
            )
            router.notify_activity(
                "compact_start", "[scribe] compacting", metadata={"round": 1}
            )
            router.notify_activity(
                "compact_complete",
                "[scribe] compacted",
                metadata={
                    "round": 1,
                    "summary": "summarized turn one",
                    "messages_compacted": 2,
                },
            )
            # The on_assistant_image OutputModule hook records an
            # assistant_image event row; emitted here (between turns) so
            # the next turn's on_processing_end snapshot covers it.
            agent._session_output.on_assistant_image(
                "out/pic.png",
                detail="high",
                source_type="tool",
                source_name="image_gen",
                revised_prompt="a terrarium at dusk",
            )
            # The agent writes scratchpad through SessionOutput on each
            # turn-end; seed a value and run one more turn so it persists
            # and the snapshot covers every activity event above.
            agent.session.scratchpad.set("project", "terrarium")
            agent.compact_manager._compact_count = 3
            agent.skills.disable("muted")
            await agent._process_event(create_user_input_event("remember the project"))

            # Widgets: a web client says hello, a widget opens, a waiter
            # takes its message, an unclaimed message drives a turn, and
            # client state is merged and recorded.
            renderer_changes = []
            router.add_renderers_listener(lambda old, new: renderer_changes.append(new))
            web_frames = asyncio.Queue()
            web = StreamOutput("scribe", web_frames, agent=agent)
            router.add_secondary(web)
            with pytest.raises(RendererUnavailable):
                await router.widgets.open("kt.ui", {"root": {}})
            web.set_client_renderers({"kt.ui": 1})
            handle = await router.widgets.open(
                "kt.ui",
                {"root": {"type": "number", "bind": "tip"}},
                state={"tip": 10},
                title="Tip",
                fallback="Tip calculator",
            )
            widget_id = handle.id
            waiter = asyncio.create_task(handle.wait({"submit"}, timeout_s=5))
            await asyncio.sleep(0)
            submit = WidgetMessage(widget_id, "submit", {"tip": 12})
            assert router.widgets.submit_message(submit) == "accepted"
            assert (await waiter).data == {"tip": 12}
            # What a page sends is a line of the chat, also when a tool waited for it.
            waiter = asyncio.create_task(handle.wait({"numbers"}, timeout_s=5))
            await asyncio.sleep(0)
            numbers = {"people": 2, "city": "Kyoto", "days": [1, 2]}
            answer = WidgetMessage(widget_id, "numbers", numbers, origin="app")
            assert router.widgets.submit_message(answer) == "accepted"
            assert (await waiter).data == numbers
            unclaimed = WidgetMessage(widget_id, "share", {"tip": 12}, origin="app")
            assert router.widgets.submit_message(unclaimed) == "accepted"
            await router.widgets.drain()
            assert router.widgets.submit_state(widget_id, {"tip": 15}) == "accepted"
            await router.widgets.drain()
            widget_turn = str(agent.controller.conversation.to_messages())
            assert f'<widget_event widget="{widget_id}"' in widget_turn
            assert 'name="share"' in widget_turn and 'trust="untrusted"' in widget_turn
            frames = [web_frames.get_nowait() for _ in range(web_frames.qsize())]
            web_types = [frame["type"] for frame in frames]
            opens = [
                f
                for f in frames
                if f["type"] == "widget" and not f.get("update_target")
            ]
            assert len(opens) == 1
            waits = [
                f["payload"]["awaiting"]
                for f in frames
                if f["type"] == "widget" and "awaiting" in f.get("payload", {})
            ]
            assert waits == [True, False] * 2, "clients see a tool's wait start and end"
            sent = [
                (f["page"], f["content"])
                for f in frames
                if f.get("activity_type") == "page_message"
            ]
            assert sent == [
                ("Tip · numbers", "people: 2, city: Kyoto, days: [1, 2]"),
                ("Tip · share", "tip: 12"),
            ]
            assert "widget_state" in web_types

            # Inline UI: a client moves the slider of the <ui> block in the
            # first reply; the state is checked against the recorded reply,
            # reaches the other client and is recorded.
            first = next(
                e
                for e in store.get_events("scribe")
                if e["type"] == "assistant_message"
                and INLINE_BLOCK in str(e["message"].get("content"))
            )
            address = (first["turn_index"], first["branch_id"])
            ((block, _),) = block_ids(INLINE_BLOCK)
            other_frames = asyncio.Queue()
            other = StreamOutput("scribe", other_frames, agent=agent)
            router.add_secondary(other)
            acks = []
            frame = {
                "ui_turn": address[0],
                "ui_branch": address[1],
                "block": block,
                "state": {"tip": 18, "ghost": 1},
            }
            handle_widget_frame(
                "inline_ui_state", frame, agent, web, "scribe", acks.append
            )
            handle_widget_frame(
                "inline_ui_state",
                {**frame, "ui_branch": address[1] + 1},
                agent,
                web,
                "scribe",
                acks.append,
            )
            await asyncio.sleep(0)
            assert [a["status"] for a in acks] == ["unknown"]
            forwarded = [other_frames.get_nowait() for _ in range(other_frames.qsize())]
            assert [
                f["state"] for f in forwarded if f["type"] == "inline_ui_state"
            ] == [{"tip": 18}]
            assert all(
                f.get("type") != "inline_ui_state"
                for f in [web_frames.get_nowait() for _ in range(web_frames.qsize())]
            ), "the sending client gets no echo"
            router.remove_secondary(other)
            router.remove_secondary(web)
            assert renderer_changes == [{"kt.ui": 1}, {}]

            # Turning a tool off is saved to the store at once.
            assert agent.set_tool_enabled("echo", False) is True
            assert store.state["scribe:disabled_tools"] == '["echo"]'
            # A skill toggle is persisted immediately, without another turn.
            assert agent.skills.disable("previous-source") is True
            await agent._session_output.drain()
            toggled = json.loads(
                store.load_scratchpad("scribe")[SCRATCHPAD_ENABLED_KEY]
            )
            assert toggled["previous-source"] is False
        finally:
            await agent.stop()

        logged = [as_shown(e) for e in store.get_events("scribe")]
        assert [
            (e["page"], e["content"])
            for e in logged
            if e["type"] == "activity:page_message"
        ] == sent, "the log holds each line once"

        inline_rows = [
            (e["ui_turn"], e["ui_branch"], e["block"], e["state"])
            for e in store.get_events("scribe")
            if e["type"] == "inline_ui_state"
        ]
        assert inline_rows == [(*address, block, {"tip": 18})]

        widget_rows = [
            (e["type"], e.get("name"), e.get("routed_to"))
            for e in store.get_events("scribe")
            if e["type"].startswith("widget")
        ]
        assert widget_rows == [
            ("widget", None, None),
            ("widget_message", "submit", "waiter"),
            ("widget_message", "numbers", "waiter"),
            ("widget_message", "share", "agent"),
            ("widget_state", None, None),
        ]

        # The SessionOutput sink restored cumulative token totals from
        # state and accumulated the live token_usage call on top.
        assert agent._session_output._total_input_tokens == 120
        assert agent._session_output._total_output_tokens == 45
        assert agent._session_output._total_cached_tokens == 30
        # The turn_token_usage activity also wrote a turn_rollup row.
        rollup = store.get_turn_rollup("scribe", 2)
        assert rollup is not None
        assert rollup["tokens_in"] == 80
        assert rollup["tokens_out"] == 20
        assert rollup["cost_usd"] == 0.0021
        rollups = store.list_turn_rollups("scribe")
        assert [r["turn_index"] for r in rollups] == [2]

        # Channel messages + job records + a sub-agent conversation
        # snapshot — the other SessionStore tables the runtime writes.
        store.save_channel_message(
            "broadcast",
            {"sender": "scribe", "content": "the scribe greets the channel"},
        )
        store.save_channel_message(
            "broadcast",
            {"sender": "scribe", "content": "a second channel broadcast message"},
        )
        store.save_job(
            "job-echo-1",
            {"tool": "echo", "status": "completed", "output": "echoed: persisted"},
        )
        # The subagent_done activity above already persisted a run-0
        # conversation via SessionOutput, so the next run index is 1.
        run = store.next_subagent_run("scribe", "research")
        assert run == 1
        store.save_subagent(
            parent="scribe",
            name="research",
            run=run,
            meta={"task": "dig into auth", "success": True, "turns": 2},
            conv_json='[{"role": "user", "content": "dig"}]',
        )
        assert store.next_subagent_run("scribe", "research") == 2

        # The append-only event log is the source of truth on resume.
        # The ``user_input`` events ARE exactly the real user turns
        # (tool-feedback messages never get a ``user_input`` event).
        events = store.get_events("scribe")
        recorded_user_turns = [
            e["content"] for e in events if e["type"] == "user_input"
        ]
        assert recorded_user_turns == [
            "introduce yourself",
            "use the echo tool",
            "remember the project",
        ]
        # The event log captured the tool call + result for turn 2.
        event_types = [e["type"] for e in events]
        assert "user_message" in event_types
        assert "tool_call" in event_types
        assert "tool_result" in event_types
        tool_results = [e for e in events if e["type"] == "tool_result"]
        assert tool_results[0]["output"] == "echoed: persisted"
        # Every recorded turn carries a stable monotonic turn_index.
        turn_indices = sorted(
            {e["turn_index"] for e in events if e["type"] == "user_input"}
        )
        assert turn_indices == [1, 2, 3]
        # The SessionOutput activity dispatch wrote one typed row each.
        token_evt = next(e for e in events if e["type"] == "token_usage")
        assert token_evt["prompt_tokens"] == 120
        assert token_evt["cached_tokens"] == 30
        assert token_evt["reasoning_tokens"] == 18
        # The turn_token_usage payload carries the metadata's turn_index
        # in its body; the event's own ``turn_index`` field is stamped
        # by SessionOutput from the agent's live turn counter.
        turn_tok_evt = next(e for e in events if e["type"] == "turn_token_usage")
        assert turn_tok_evt["prompt_tokens"] == 80
        assert turn_tok_evt["reasoning_tokens"] == 7
        sa_call = next(e for e in events if e["type"] == "subagent_call")
        assert sa_call["task"] == "dig into auth"
        sa_result = next(e for e in events if e["type"] == "subagent_result")
        assert sa_result["name"] == "research"
        assert sa_result["output"] == "auth uses JWT"
        pad_evt = next(e for e in events if e["type"] == "scratchpad_write")
        assert pad_evt["key"] == "project"
        compact_done = next(e for e in events if e["type"] == "compact_complete")
        assert compact_done["summary"] == "summarized turn one"
        img_evt = next(e for e in events if e["type"] == "assistant_image")
        assert img_evt["url"] == "out/pic.png"
        assert img_evt["revised_prompt"] == "a terrarium at dusk"
        # The token_usage handler also rolled cumulative totals into state.
        usage_state = store.state.get("scribe:token_usage")
        assert usage_state["total_input_tokens"] == 120
        assert usage_state["total_cached_tokens"] == 30
        # What the tokens cost, and that a subscription paid, came along.
        assert usage_state["cost_usd"] == usage_state["covered_usd"] == 0.0021
        assert token_evt["covered_tokens"] == 165
        assert rollup["cost_usd"] == 0.0021

        # token_usage() read API derives per-loop counters from events.
        usage = store.token_usage("scribe")
        assert usage["prompt_tokens"] == 120
        assert usage["completion_tokens"] == 45
        # token_usage(agent=None) is a hard error — no silent "main" pick.
        with pytest.raises(ValueError, match="explicit agent name"):
            store.token_usage(None)
        # include_subagents surfaces the research run keyed by its path.
        # The subagent_done activity carried prompt=10/completion=5, and
        # the explicit save_subagent above added a second run with no
        # event tokens — so it falls back to the zero shape.
        sub_usage = store.token_usage("scribe", include_subagents=True)
        sub_map = sub_usage["subagents"]
        assert "scribe:subagent:research:0" in sub_map
        assert sub_map["scribe:subagent:research:0"]["prompt_tokens"] == 10
        assert sub_map["scribe:subagent:research:0"]["completion_tokens"] == 5
        assert sub_map["scribe:subagent:research:1"] == {
            "total_tokens": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "cached_tokens": 0,
        }
        # include_attached is always a dict even with no attached agents.
        att_usage = store.token_usage("scribe", include_attached=True)
        assert att_usage["attached"] == {}
        # by_turn reads the turn_rollup table written by turn_token_usage.
        by_turn = store.token_usage("scribe", by_turn=True)["by_turn"]
        assert {"turn_index": 2, "prompt": 80, "completion": 20, "cached": 10} in (
            by_turn
        )
        # token_usage_all_loops enumerates every controller loop: the
        # main agent first, then each sub-agent run by path.
        loops = dict(store.token_usage_all_loops())
        assert "scribe" in loops
        assert loops["scribe"]["prompt_tokens"] == 120
        assert "scribe:subagent:research:0" in loops
        assert loops["scribe:subagent:research:0"]["completion_tokens"] == 5

        # Resumable triggers ride this same store through runtime
        # mutations. Install two timers through the live agent's public
        # API and delete one: TriggerManager.remove must converge the
        # persisted snapshot on disk, or resume resurrects the deleted id.
        hb_id = await agent.add_trigger(TimerTrigger(interval=3600, prompt="tick"))
        t2_id = await agent.add_trigger(TimerTrigger(interval=3600, prompt="tock"))
        installed = {t["trigger_id"] for t in store.load_triggers("scribe")}
        assert {hb_id, t2_id} <= installed
        assert store.load_triggers("nobody") == []
        assert await agent.remove_trigger(hb_id) is True
        assert [t["trigger_id"] for t in store.load_triggers("scribe")] == [t2_id]

        # ── History paging + detail over the shared session pager ─────
        # The runtime writes raw physical event + channel records; the
        # shared ``session.history_records`` pager returns bounded,
        # cursor-driven pages over those exact records (the same backend
        # the live/saved HTTP routes expose).
        sid = session_path.stem
        page = history_page(store, "scribe", session_id=sid, stream="events", limit=5)
        page_hp = page["history_page"]
        assert page_hp["version"] == 1
        assert page_hp["stream"] == "events"
        assert page_hp["history_id"] and len(page_hp["history_id"]) == 16
        assert page["messages"] == []
        assert page["events"]
        page_keys = [e["_history_key"] for e in page["events"]]
        assert all(k.startswith("events:") for k in page_keys)

        # ``before`` walks older; ``after`` walks newer — the two pages
        # stitch into one contiguous span without holes or duplicates.
        older_page = history_page(
            store,
            "scribe",
            session_id=sid,
            stream="events",
            limit=5,
            before=page_hp["before"],
            history_id=page_hp["history_id"],
        )
        assert older_page["history_page"]["history_id"] == page_hp["history_id"]
        older_keys = [e["_history_key"] for e in older_page["events"]]
        assert older_keys and older_keys != page_keys
        assert set(older_keys).isdisjoint(set(page_keys))
        back_page = history_page(
            store,
            "scribe",
            session_id=sid,
            stream="events",
            limit=5,
            after=older_page["history_page"]["after"],
            history_id=older_page["history_page"]["history_id"],
        )
        assert [e["_history_key"] for e in back_page["events"]] == page_keys

        # A stale history identity signals a reset, never a wrong payload.
        stale_page = history_page(
            store,
            "scribe",
            session_id=sid,
            stream="events",
            limit=5,
            before=page_hp["before"],
            history_id="0000000000000000",
        )
        assert stale_page["history_page"]["reset_required"] is True
        assert stale_page["events"] == []

        # Channel records page the ``channel`` stream with their own
        # physical identity (no invented event id) and stable cursors.
        chan = history_page(
            store, "ch:broadcast", session_id=sid, stream="channel", limit=1
        )
        chan_hp = chan["history_page"]
        assert chan_hp["stream"] == "channel"
        assert chan_hp["has_older"] is True
        assert len(chan["messages"]) == 1
        chan_older = history_page(
            store,
            "ch:broadcast",
            session_id=sid,
            stream="channel",
            limit=1,
            before=chan_hp["before"],
            history_id=chan_hp["history_id"],
        )
        assert len(chan_older["messages"]) == 1
        assert chan_older["messages"] != chan["messages"]

        # Detail resolves the full raw record behind an opaque ref cursor,
        # returning the identical ``_history_key`` for both streams.
        detail = history_detail(
            store,
            "scribe",
            session_id=sid,
            stream="events",
            ref=page_hp["after"],
            history_id=page_hp["history_id"],
        )
        assert detail["record"]["_history_key"] == page_keys[-1]
        assert detail["history_page"]["version"] == 1
        assert detail["history_page"]["stream"] == "events"
        assert detail["history_page"]["history_id"] == page_hp["history_id"]
        chan_detail = history_detail(
            store,
            "ch:broadcast",
            session_id=sid,
            stream="channel",
            ref=chan_hp["after"],
            history_id=chan_hp["history_id"],
        )
        assert (
            chan_detail["record"]["_history_key"]
            == chan["messages"][-1]["_history_key"]
        )

        # A store that never streamed physical events keeps its history
        # ONLY in the conversation snapshot; the default ``events`` page
        # falls back to the ``snapshot`` stream rather than returning an
        # empty window or fabricating event ids for legacy sessions.
        snap_dir = tmp_path / "snapper"
        snap_dir.mkdir()
        snap_path = snap_dir / "snapper.kohakutr.v2"
        snap_store = _new_store(snap_path, config_path=config_path, agents=["snapper"])
        snap_store.save_conversation(
            "snapper",
            [
                {"role": "user", "content": "snapshot question"},
                {"role": "assistant", "content": "snapshot answer"},
            ],
        )
        snap_page = history_page(
            snap_store, "snapper", session_id=snap_path.stem, stream="events"
        )
        assert snap_page["history_page"]["stream"] == "snapshot"
        assert snap_page["messages"] and not snap_page["events"]
        snap_store.close()
        store.close()

        # ---- version probe + session-type detection on the closed file ----
        # detect_format_version reads the stamped version off disk.
        assert detect_format_version(session_path) == FORMAT_VERSION
        source_bytes = session_path.read_bytes()
        source_mtime = session_path.stat().st_mtime_ns
        assert detect_format_version(session_path.as_uri()) == FORMAT_VERSION
        assert read_session_meta(session_path.as_uri())["agents"] == ["scribe"]
        selected_meta = read_metadata_candidate(
            session_path, eligible=True, keys=("agents", "format_version", "absent")
        )
        assert selected_meta.meta == {
            "agents": ["scribe"],
            "format_version": FORMAT_VERSION,
        }
        with SessionReadView(session_path.as_uri()) as view:
            assert try_fast(session_path, eligible=True).reason == "legacy_enrolled"
            selected = view.items("events", prefix="scribe:e")
            first_key, first_event = next(selected)
            assert view.get("meta", "agents") == ["scribe"]
            selected_events = [first_event, *(event for _, event in selected)]
            assert selected_events == events
            assert first_key.startswith("scribe:e")
        admission = try_fast(session_path, eligible=True)
        assert admission.lease is not None, admission.reason
        admission.lease.finish(source_released=True)
        assert session_path.read_bytes() == source_bytes
        assert session_path.stat().st_mtime_ns == source_mtime
        # A missing path is a hard FileNotFoundError, not a silent 1.
        with pytest.raises(FileNotFoundError):
            detect_format_version(tmp_path / "nope.kohakutr.v2")
        # detect_session_type reads config_type out of meta.
        assert detect_session_type(session_path) == "agent"

        with SessionReadView(session_path) as view:
            inspection_meta = dict(view.items("meta"))
            inspection_state = dict(view.items("state"))
        repo_root = Path(__file__).resolve().parents[3]
        inspection = await asyncio.to_thread(
            subprocess.run,
            [
                sys.executable,
                str(repo_root / "scripts" / "inspect_session.py"),
                str(session_path),
                "--all",
                "--search",
                "channel",
            ],
            cwd=tmp_path,
            env={**os.environ, "PYTHONPATH": str(repo_root / "src")},
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        assert inspection.returncode == 0, inspection.stderr
        assert f"  scribe: {len(events)} events" in inspection.stdout
        assert "a second channel broadcast message" in inspection.stdout
        assert "Search: 'channel'" in inspection.stdout
        assert "(0 results)" not in inspection.stdout
        with SessionReadView(session_path) as view:
            assert dict(view.items("meta")) == inspection_meta
            assert dict(view.items("state")) == inspection_state
            assert [
                event for _, event in view.items("events", prefix="scribe:e")
            ] == events

        # ---- phase 2: reopen the file fresh, resume the agent ----
        reopened = SessionStore(str(session_path))
        try:
            # Counters were rebuilt from disk — no events lost on reopen.
            assert reopened.get_events("scribe") == events
            # Channel + sub-agent counters survived the reopen: the next
            # write picks up where the closed store left off rather than
            # overwriting key m000000 / run 0.
            channel_msgs = reopened.get_channel_messages("broadcast")
            assert [m["content"] for m in channel_msgs] == [
                "the scribe greets the channel",
                "a second channel broadcast message",
            ]
            assert reopened._next_channel_seq("broadcast") == 2
            # Two research runs were saved (run 0 via SessionOutput, run 1
            # explicitly) — the counter restored to the next free index.
            assert reopened.next_subagent_run("scribe", "research") == 2
            # The trigger deletion converged across processes: a fresh
            # handle sees only the survivor, never the deleted id.
            assert [t["trigger_id"] for t in reopened.load_triggers("scribe")] == [
                t2_id
            ]
            # Job records round-tripped through the jobs table.
            job = reopened.load_job("job-echo-1")
            assert job["status"] == "completed"
            assert reopened.load_job("missing-job") is None
            # Sub-agent conversation + meta round-tripped (run 1 = the
            # explicit save above).
            sa_meta = reopened.load_subagent_meta("scribe", "research", 1)
            assert sa_meta["success"] is True
            sa_conv = reopened.load_subagent_conversation("scribe", "research", 1)
            assert "dig" in sa_conv
            assert reopened.load_subagent_meta("scribe", "research", 9) is None
        finally:
            reopened.close()

        settings = Path(os.environ["KT_CONFIG_DIR"]) / "skill-settings.yaml"
        settings.write_text(
            "skill_discovery: {default: {user: [kt]}}", encoding="utf-8"
        )
        resumed_agent, resumed_store = resume_agent(session_path)
        assert "previous-source" not in resumed_agent.skills.names()
        # The skill switched off stays off, in the registry and in the prompt,
        # and switching another one afterwards does not bring it back.
        assert resumed_agent.skills.get("muted").enabled is False
        assert resumed_agent.skills.get("tuned").enabled is True
        assert "- `tuned`" in resumed_agent.get_system_prompt()
        assert "- `muted`" not in resumed_agent.get_system_prompt()
        resumed_agent.skills.disable("tuned")
        assert json.loads(
            resumed_agent.session.scratchpad.get(SCRATCHPAD_ENABLED_KEY)
        ) == {"muted": False, "previous-source": False, "tuned": False}
        # The saved tool switch is applied before the agent runs anything.
        assert resumed_agent.disabled_tools == frozenset({"echo"})
        # ``resume_agent`` returns the agent un-started (the caller runs
        # it). ``start()`` builds the compact manager, which restores
        # compact_count from the re-attached store.
        await resumed_agent.start()
        try:
            # The agent was rebuilt from the config_path in meta and
            # re-aligned to the saved name.
            assert resumed_agent.config.name == "scribe"
            # The resumed conversation, rebuilt from the event log,
            # carries every recorded user turn in order. Tool-feedback
            # messages also land as role=user, so the real turns are an
            # ordered subsequence — extract them by exact match.
            resumed_messages = resumed_agent.controller.conversation.to_messages()
            resumed_user_msgs = [
                m["content"] for m in resumed_messages if m.get("role") == "user"
            ]
            recovered = [m for m in resumed_user_msgs if m in recorded_user_turns]
            assert recovered == recorded_user_turns
            # An assistant turn from the live run survived the round-trip.
            assert any(
                m.get("role") == "assistant" and "scribe" in str(m.get("content", ""))
                for m in resumed_messages
            )
            # The tool result the agent produced survived the
            # round-trip into the resumed conversation (the runtime
            # feeds tool output back as a turn-feedback message, so it
            # rides along in the restored snapshot).
            assert any(
                "echoed: persisted" in str(m.get("content", ""))
                for m in resumed_messages
            )
            # Files it knew before the restart are still known by name.
            assert task_note("end ode.md", resumed_agent.known_files) == (
                "[Known files with these names: ode.md = drafts/ode.md]"
            )
            # Scratchpad restored exactly.
            assert resumed_agent.session.scratchpad.get("project") == "terrarium"
            restored_toggle = json.loads(
                resumed_agent.session.scratchpad.get(SCRATCHPAD_ENABLED_KEY)
            )
            assert restored_toggle["previous-source"] is False
            # Inline UI state came back from the recorded rows, and the
            # resumed agent still accepts edits for the same block.
            inline = resumed_agent.output_router.inline_ui
            assert inline.get(*address, block) == {"tip": 18}
            assert inline.submit(*address, block, {"tip": 21}) == "accepted"
            assert inline.get(*address, block) == {"tip": 21}
            assert resumed_agent.compact_manager._compact_count == 3
            # The store was re-attached and marked running for continued
            # recording.
            assert resumed_store.load_meta()["status"] == "running"
            assert resumed_store.load_meta()["format_version"] == FORMAT_VERSION
            # The saved resumable triggers were staged onto the agent for
            # the trigger manager to pick up — including the delete: only
            # the surviving timer is staged, never the removed one.
            staged = getattr(resumed_agent, "_pending_resume_triggers", None)
            assert staged and staged[0]["trigger_id"] == t2_id
            # The pin came back once, from session state, outside the history.
            pins = resumed_agent.controller.pinned
            assert [key for key, _ in pins.pinned()] == ["persona"]
            assert pins.image_count() == 1
            assert "PINNED-PERSONA" not in str(resumed_messages)
            wire = pins.apply(resumed_messages)
            assert wire[1]["content"][0]["text"] == "PINNED-PERSONA"
            assert str(wire).count("PINNED-PERSONA") == 1
            pin_message(resumed_agent, "persona", "user", "PINNED-PERSONA v2")
            saved = resumed_store.state[pinned_state_key("scribe")]
            assert [e["message"]["content"] for e in saved] == ["PINNED-PERSONA v2"]
            assert unpin_message(resumed_agent, "persona") is True
            assert resumed_store.state[pinned_state_key("scribe")] == []
            assert len(pins) == 0
            # A message to the widget from before the restart rebuilds the
            # widget registry from the store and reaches the resumed agent.
            widgets = resumed_agent.output_router.widgets
            recalc = WidgetMessage(widget_id, "recalc", {"tip": 18})
            assert widgets.submit_message(recalc) == "accepted"
            await widgets.drain()
            assert widgets.registry.get(widget_id).state == {"tip": 15}
            resumed_turn = str(resumed_agent.controller.conversation.to_messages())
            assert 'name="recalc"' in resumed_turn and '"tip": 18' in resumed_turn

            # The switch is kept by name: an echo tool registered after the
            # resume stays off and leaves the catalog until turned back on.
            resumed_agent.add_tool(_EchoTool())
            assert resumed_agent.is_tool_enabled("echo") is False
            native_names = {
                schema.name
                for schema in resumed_agent.controller._get_native_tool_schemas()
            }
            assert "echo" not in native_names
            assert resumed_agent.set_tool_enabled("echo", True) is True
            assert resumed_store.state["scribe:disabled_tools"] == "[]"
        finally:
            await resumed_agent.stop()
            resumed_store.close()

        # ---- resume again, this time forcing the ``plain`` IO mode ----
        # resume_agent builds CLI input + stdout output from io_mode and
        # still restores the full conversation.
        plain_agent, plain_store = resume_agent(session_path, io_mode="plain")
        try:
            assert type(plain_agent.input).__name__ == "CLIInput"
            assert type(plain_agent.output_router.default_output).__name__ == (
                "StdoutOutput"
            )
            plain_users = [
                m["content"]
                for m in plain_agent.controller.conversation.to_messages()
                if m.get("role") == "user"
            ]
            assert all(t in plain_users for t in recorded_user_turns)
        finally:
            plain_store.close()
        legacy = SessionStore(session_path)
        try:
            legacy_messages = legacy.load_conversation("scribe")
            legacy_messages.append(
                {
                    "role": "assistant",
                    "content": "Only the legacy snapshot contains this answer.",
                }
            )
            # Saved before checkpoints were ever recorded.
            legacy.conversation.delete("scribe")
            legacy.conversation["scribe"] = legacy_messages
            legacy.state["scribe:snapshot_event_id"] = legacy.max_event_id("scribe")
            legacy.append_event(
                "scribe",
                "plugin_hook_timing",
                {"hook": "post_llm_call", "duration_s": 0.0},
                turn_index=3,
                branch_id=1,
                parent_branch_path=[[1, 1], [2, 1]],
            )
        finally:
            legacy.close(update_status=False)
        legacy_agent, legacy_store = await resume_agent_async(session_path)
        try:
            legacy_wire = legacy_agent.controller.conversation.to_messages()
            assert (
                legacy_wire[-1]["content"]
                == "Only the legacy snapshot contains this answer."
            )
            assert [
                message["content"]
                for message in legacy_wire
                if message.get("role") == "user"
                and message["content"] in recorded_user_turns
            ] == recorded_user_turns
            assert any(
                "echoed: persisted" in str(message.get("content"))
                for message in legacy_wire
            )
            assert legacy_agent._turn_index == 3
            assert legacy_agent._branch_id == 1
            assert legacy_agent._parent_branch_path == [(1, 1), (2, 1)]
            assert legacy_agent.session.scratchpad.get("project") == "terrarium"
            assert (
                legacy_agent._pending_resume_events[-1]["type"] == "plugin_hook_timing"
            )
        finally:
            await legacy_agent._session_output.drain()
            await asyncio.to_thread(legacy_store.close, update_status=False)

        # Resume interrupted output through the async API, then stop with a
        # short tail that never reached the durable streaming checkpoint. The
        # interrupted process also waited for an answer.
        interrupted = SessionStore(str(session_path))
        interrupted_text = "interrupted async response" * 512
        try:
            interrupted_output = SessionOutput("scribe", interrupted, None)
            for _ in range(40):
                await interrupted_output.write_stream("an answer that ended" * 30)
            await interrupted_output.flush()
            for offset in range(0, len(interrupted_text), 512):
                await interrupted_output.write_stream(
                    interrupted_text[offset : offset + 512]
                )
            await interrupted_output.drain()
            question = {"widget_id": "ask_dead", "renderer": "kt.ask_text"}
            interrupted.append_event(
                "scribe", "widget", {**question, "interactive": True}
            )
        finally:
            interrupted.close(update_status=False)
        async_agent, async_store = await resume_agent_async(session_path)
        try:
            await async_agent._session_output.drain()
            late = WidgetMessage("ask_dead", "cancel")
            widgets = async_agent.output_router.widgets
            assert widgets.submit_message(late) == "unknown"
            await async_agent._session_output.write_stream("graceful tail")
            await async_agent._session_output.stop()
            await async_agent._session_output.flush()
        finally:
            await asyncio.to_thread(async_store.close, update_status=False)
        verified = SessionStore(str(session_path), writer_lock=True)
        try:
            chunks = [
                e["content"]
                for e in verified.get_events("scribe")
                if e["type"] == "text_chunk"
            ]
            assert chunks[-2:] == [interrupted_text, "graceful tail"]
            closes = [
                (e["widget_id"], e["reason"])
                for e in verified.get_events("scribe")
                if e["type"] == "widget_close"
            ]
            assert closes == [("ask_dead", "cancelled")]
            assert not verified.state.get("scribe:open_text")
        finally:
            verified.close(update_status=False)

        fallback = SessionStore(session_path)
        canonical = {
            "role": "assistant",
            "content": [
                {"type": "text", "text": "canonical resumed answer"},
                {
                    "type": "image_url",
                    "image_url": {
                        "url": (
                            "data:image/png;base64,"
                            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII="
                        )
                    },
                },
            ],
            "reasoning_content": "preserved reasoning",
        }
        try:
            _, anchor = fallback.append_event(
                "scribe",
                "assistant_round_start",
                {},
                turn_index=3,
                branch_id=1,
                parent_branch_path=[(1, 1), (2, 1)],
            )
            fallback.append_event(
                "scribe",
                "assistant_message",
                {"round_start_event_id": anchor, "message": canonical},
                turn_index=3,
                branch_id=1,
                parent_branch_path=[(1, 1), (2, 1)],
            )
            snapshot = fallback.load_conversation("scribe")
            fallback.save_conversation("scribe", snapshot)
            fallback.save_branch_snapshot(
                "scribe",
                snapshot,
                branch={
                    "turn_index": 3,
                    "branch_id": 2,
                    "parent_branch_path": [(1, 1), (2, 1)],
                },
                watermark=fallback.max_event_id("scribe"),
            )
            expected_pending = fallback.get_resumable_events("scribe")
        finally:
            fallback.close(update_status=False)
        replay_counts = []
        replay_indexes = []
        replaying = False
        replay = _resume_branch_mod.replay_with_settled_tools

        def observe_replay(events, **kwargs):
            nonlocal replaying
            replay_counts.append(len(events))
            replaying = True
            try:
                return replay(events, **kwargs)
            finally:
                replaying = False

        log_indexes = []
        index = _history_mod.index_parent_paths
        log_reads = []
        get_events = SessionStore.get_events

        def observe_event_read(store, namespace, *args, **kwargs):
            if namespace == "scribe":
                log_reads.append(namespace)
            return get_events(store, namespace, *args, **kwargs)

        def observe_index(events):
            if replaying:
                replay_indexes.append(tuple(map(id, events)))
            else:
                log_indexes.append([event.get("event_id") for event in events])
            return index(events)

        with monkeypatch.context() as tracing:
            tracing.setattr(
                _resume_branch_mod, "replay_with_settled_tools", observe_replay
            )
            tracing.setattr(_resume_mod, "index_parent_paths", observe_index)
            tracing.setattr(_resume_branch_mod, "index_parent_paths", observe_index)
            tracing.setattr(_history_mod, "index_parent_paths", observe_index)
            tracing.setattr(_message_history_mod, "index_parent_paths", observe_index)
            tracing.setattr(SessionStore, "get_events", observe_event_read)
            fallback_agent, fallback_store = await resume_agent_async(session_path)
        try:
            # The image check and the restore share one read of the log.
            assert log_reads == ["scribe"]
            raw = fallback_store.get_events("scribe")
            with monkeypatch.context() as tracing:
                tracing.setattr(SessionStore, "get_events", observe_event_read)
                fallback_agent.attach_session_store(None)
                await fallback_agent.start()
                assert fallback_agent.compact_manager._compact_count == 0
                assert fallback_agent.compact_manager._last_compact_time == 0.0
                fallback_agent.attach_session_store(fallback_store)
                fallback_agent.attach_session_store(fallback_store)
                assert log_reads == ["scribe"]
            wire = fallback_agent.controller.conversation.to_messages()
            assert [
                m["content"]
                for m in wire
                if m.get("role") == "user" and m["content"] in recorded_user_turns
            ] == recorded_user_turns
            assert wire[-1]["content"] == canonical["content"]
            assert wire[-1]["reasoning_content"] == canonical["reasoning_content"]
            assert (fallback_agent._turn_index, fallback_agent._branch_id) == (3, 1)
            assert fallback_agent._parent_branch_path == [(1, 1), (2, 1)]
            assert fallback_agent._context_cutoff_event_id == 0
            assert fallback_agent.session.scratchpad.get("project") == "terrarium"
            assert [
                t["trigger_id"] for t in fallback_agent._pending_resume_triggers
            ] == [t2_id]
            assert fallback_agent._pending_resume_events == expected_pending
            assert replay_counts == [len(raw)]
            assert len(replay_indexes) == 2
            assert replay_indexes[0] != replay_indexes[1]
            assert log_indexes[0] == [event["event_id"] for event in raw]
            assert len(log_indexes) == 2
            continuation_llm = ScriptedLLM(["continued after recovery"])
            fallback_agent.llm = fallback_agent.controller.llm = continuation_llm
            result = await fallback_agent.run("continue recovered history")
            assert result.text == "continued after recovery"
            assert (fallback_agent._turn_index, fallback_agent._branch_id) == (4, 1)
            assert fallback_agent._parent_branch_path == [(1, 1), (2, 1), (3, 1)]
            continued_messages = [
                dict(message.to_dict(), metadata=message.metadata)
                for message in fallback_agent.controller.conversation.get_messages()
            ]
        finally:
            await fallback_agent.stop()
            await fallback_agent._session_output.drain()
            await asyncio.to_thread(fallback_store.close, update_status=False)

        continued_agent, continued_store = await resume_agent_async(session_path)
        try:
            assert [
                dict(message.to_dict(), metadata=message.metadata)
                for message in continued_agent.controller.conversation.get_messages()
            ] == continued_messages
            assert (continued_agent._turn_index, continued_agent._branch_id) == (4, 1)
            assert continued_agent._parent_branch_path == [(1, 1), (2, 1), (3, 1)]
            assert continued_agent._context_cutoff_event_id == 0
            assert continued_agent.session.scratchpad.get("project") == "terrarium"
            assert (
                continued_agent._pending_resume_events
                == continued_store.get_resumable_events("scribe")
            )
            assert [
                t["trigger_id"] for t in continued_agent._pending_resume_triggers
            ] == [t2_id]
            persisted_users = [
                event
                for event in continued_store.get_events("scribe")
                if event["type"] == "user_message"
            ]
            assert persisted_users[-1]["content"] == "continue recovered history"
            assert (
                persisted_users[-1]["turn_index"],
                persisted_users[-1]["branch_id"],
            ) == (4, 1)
        finally:
            await continued_agent._session_output.drain()
            await asyncio.to_thread(continued_store.close, update_status=False)

        # An unknown io_mode is rejected loudly before any agent is built.
        with pytest.raises(ValueError, match="Unknown IO mode"):
            resume_agent(session_path, io_mode="bogus-mode")

        # ---- the Session facade + Wave-F attach/detach workflow ----
        # ``Session`` wraps a store + optional agent; attaching an agent
        # routes its events under a ``<host>:attached:<role>:<seq>``
        # namespace (mirrors studio/sessions + attachment_service).
        host_path = tmp_path / "host.kohakutr.v2"
        host_store = _new_store(host_path, config_path=config_path, agents=["scribe"])
        host_session = Session(host_store, name="host-session")
        assert host_session.name == "host-session"
        assert host_session.path == str(host_path)
        assert host_session.store is host_store

        patched_llm["script"] = ["The attached helper reporting in."]
        helper = Agent.from_path(config_path)
        await helper.start()
        try:
            # attach_agent routes a fresh SessionOutput sink under the
            # attached namespace; its turns land there, not under host.
            host_store.submit(
                host_store.append_event,
                "scribe",
                "text_chunk",
                {"content": "host output before attachment"},
            )
            host_session.attach_agent(helper, role="helper")
            attach_state = get_attach_state(helper)
            assert attach_state is not None
            assert attach_state["role"] == "helper"
            assert attach_state["host"] == "scribe"
            attached_prefix = attach_state["prefix"]
            assert attached_prefix == "scribe:attached:helper:0"
            # Re-attaching to the SAME session is an idempotent no-op.
            host_session.attach_agent(helper, role="helper")
            # Attaching to a DIFFERENT session is refused.
            other_store = _new_store(
                tmp_path / "other.kohakutr.v2",
                config_path=config_path,
                agents=["scribe"],
            )
            other_session = Session(other_store, name="other")
            with pytest.raises(AlreadyAttachedError):
                other_session.attach_agent(helper, role="helper")
            other_store.close()

            # Run a turn — the helper's events go to the attached prefix.
            # SessionOutput (the attach sink) does NOT record user_input
            # itself (the agent's own store does that), but the streamed
            # assistant text lands under the attached namespace.
            await helper._process_event(create_user_input_event("attached turn one"))
            attached_events = host_store.get_events(attached_prefix)
            attached_text = "".join(
                e.get("content", "")
                for e in attached_events
                if e["type"] == "text_chunk"
            )
            assert "attached helper reporting in" in attached_text
            assert any(e["type"] == "processing_end" for e in attached_events)
            # The host namespace carries the agent_attached lineage event.
            host_events = await host_store.run(host_store.get_events, "scribe")
            assert [e["type"] for e in host_events] == ["text_chunk", "agent_attached"]
            assert host_events[0]["content"] == "host output before attachment"
            assert host_events[0]["event_id"] < host_events[1]["event_id"]
            # discover_attached_agents surfaces the attached namespace.
            discovered = host_store.discover_attached_agents()
            assert any(d["namespace"] == attached_prefix for d in discovered)
            # token_usage(include_attached=True) keys it under the prefix.
            host_usage = host_store.token_usage("scribe", include_attached=True)
            assert attached_prefix in host_usage["attached"]

            # detach unwires the sink and emits the agent_detached event.
            host_session.detach_agent(helper)
            assert get_attach_state(helper) is None
            host_events_after = await host_store.run(host_store.get_events, "scribe")
            assert any(e["type"] == "agent_detached" for e in host_events_after)
            # Detaching an unattached agent is a hard error.
            with pytest.raises(NotAttachedError):
                host_session.detach_agent(helper)
        finally:
            await helper.stop()

        # Session.fork is the async facade over SessionStore.fork: it
        # off-threads the copy and returns a new Session with no agent.
        host_store.flush()
        host_fork_point = host_store.get_events("scribe")[0]["event_id"]
        forked_session = await host_session.fork(
            at_event_id=host_fork_point, name="host-child"
        )
        try:
            assert forked_session.name == "host-child"
            assert forked_session.agent is None
            assert Path(forked_session.path).exists()
            child_meta = forked_session.store.load_meta()
            assert child_meta["lineage"]["fork"]["fork_point"] == host_fork_point
        finally:
            forked_session.store.close()
        host_store.close()

        for tool_format in ("bracket", "native"):
            clean_config = _write_agent_config(
                tmp_path / f"checkpoint-{tool_format}",
                name="plain",
                tool_format=tool_format,
            )
            clean_path = tmp_path / f"checkpoint-{tool_format}.kohakutr"
            clean_llm = (
                _NativeEchoLLM()
                if tool_format == "native"
                else ScriptedLLM(["[/echo]retained result[echo/]", "tool completed"])
            )
            clean_agent = await Agent.build(
                clean_config, llm=clean_llm, io="headless", tools=[_EchoTool()]
            )
            clean_store = _new_store(
                clean_path, config_path=clean_config, agents=["plain"]
            )
            clean_agent.attach_session_store(clean_store)
            try:
                await clean_agent.start()
                assert (await clean_agent.run("use echo once")).text.endswith(
                    "tool completed"
                )
                initial_context = clean_agent.controller.conversation.snapshot_messages(
                    preserve_pending_tail=True
                )
                original_events = await clean_store.run(clean_store.get_events, "plain")
                assert any(e["type"] == "tool_result" for e in original_events)
            finally:
                await clean_agent.stop()
                clean_store.close(update_status=False)

            native_pair = [
                m for m in initial_context if m.get("tool_calls") or m["role"] == "tool"
            ]
            if tool_format == "native":
                assert native_pair[0]["tool_calls"] == [
                    {
                        "id": "echo-1",
                        "type": "function",
                        "function": {
                            "name": "echo",
                            "arguments": '{"content":"retained result"}',
                        },
                    }
                ]
                assert native_pair[0]["content"] in (None, "")
                assert native_pair[1]["tool_call_id"] == "echo-1"
                assert "echoed: retained result" in native_pair[1]["content"]
            expected_context = initial_context
            # Opening a file reads the last event, for its id.
            historical_keys = {
                f"plain:e{index:06d}"
                for index in range(clean_store._event_seq["plain"] - 1)
            }
            full_reads = []
            get_events = SessionStore.get_events
            read_branches = _branch_index_mod.read_prefix

            def observe_full_read(store, *args, **kwargs):
                full_reads.append("get_events")
                return get_events(store, *args, **kwargs)

            def observe_branch_read(*args, **kwargs):
                full_reads.append("branch_index")
                return read_branches(*args, **kwargs)

            for next_turn in (2, 3, 4, 5):
                if next_turn >= 4:
                    editor = SessionStore(clean_path)
                    try:
                        point = editor._resume_point
                        assert point is not None
                        if next_turn == 4:
                            point["version"] = 99
                        else:
                            editor.state["plain:branch_view"] = {"1": 1}
                        editor.state[POINT_KEY] = point
                    finally:
                        editor.close(update_status=False)
                full_reads.clear()
                next_llm = ScriptedLLM([f"continued {next_turn}"])
                with monkeypatch.context() as checkpoint_reads:
                    for method in ("get", "__getitem__", "get_many"):
                        original_read = getattr(KVault, method)

                        def observe_payload(
                            self, key, *args, _read=original_read, **kwargs
                        ):
                            requested = key if isinstance(key, (list, tuple)) else [key]
                            if any(
                                (k.decode() if isinstance(k, bytes) else k)
                                in historical_keys
                                for k in requested
                            ):
                                full_reads.append("historical_payload")
                            return _read(self, key, *args, **kwargs)

                        checkpoint_reads.setattr(KVault, method, observe_payload)
                    checkpoint_reads.setattr(
                        SessionStore, "get_events", observe_full_read
                    )
                    checkpoint_reads.setattr(
                        _branch_index_mod, "read_prefix", observe_branch_read
                    )
                    continued, continuation_store = await resume_agent_async(
                        clean_path,
                        llm=next_llm,
                        input_module=NoneInput(),
                        output_module=NoneOutput(),
                    )
                    try:
                        assert (
                            continued.controller.conversation.snapshot_messages(
                                preserve_pending_tail=True
                            )
                            == expected_context
                        )
                        continued.add_tool(_EchoTool())
                        await continued.start()
                        assert (
                            await continued.run(f"continue {next_turn}")
                        ).text == f"continued {next_turn}"
                        assert (continued._turn_index, continued._branch_id) == (
                            next_turn,
                            1,
                        )
                        assert next_llm.call_count == 1
                        assert "echoed: retained result" in str(next_llm.last_messages)
                        if tool_format == "native":
                            for saved in native_pair:
                                assert {
                                    k: v for k, v in saved.items() if k != "metadata"
                                } in next_llm.last_messages
                        expected_context = (
                            continued.controller.conversation.snapshot_messages(
                                preserve_pending_tail=True
                            )
                        )
                    finally:
                        await continued.stop()
                        historical_keys.update(
                            f"plain:e{index:06d}"
                            for index in range(
                                continuation_store._event_seq["plain"] - 1
                            )
                        )
                        continuation_store.close(update_status=False)
                if next_turn < 4:
                    assert full_reads == []
                else:
                    assert "get_events" in full_reads
                    assert "historical_payload" in full_reads
            verified = SessionStore(clean_path)
            try:
                continued_events = verified.get_events("plain")
                assert [e for e in continued_events if e["type"] == "tool_result"] == [
                    e for e in original_events if e["type"] == "tool_result"
                ]
                user_events = [
                    e for e in continued_events if e["type"] == "user_message"
                ]
                assert [(e["turn_index"], e["branch_id"]) for e in user_events] == [
                    (1, 1),
                    (2, 1),
                    (3, 1),
                    (4, 1),
                    (5, 1),
                ]
                assert len({e["event_id"] for e in continued_events}) == len(
                    continued_events
                )
            finally:
                verified.close(update_status=False)
            await _answer_a_tool_turn_again(clean_path, tool_format)

        background_config = _write_agent_config(tmp_path / "undelivered", name="plain")
        background_path = tmp_path / "undelivered.kohakutr"
        background = _GatedBackgroundEcho()
        background_agent = await Agent.build(
            background_config,
            io="headless",
            tools=[background],
            llm=ScriptedLLM(["[/echo]late-checkpoint-result[echo/]", "later reply"]),
        )
        background_store = _new_store(
            background_path, config_path=background_config, agents=["plain"]
        )
        background_agent.attach_session_store(background_store)
        await background_agent.start()
        completed = asyncio.Event()
        on_complete = background_agent.executor._on_complete
        finalize = background_agent._finalize_processing

        def record_completion(event):
            on_complete(event)
            completed.set()

        async def finish_with_undelivered_result(*args, **kwargs):
            background.release.set()
            await asyncio.wait_for(completed.wait(), 5)
            assert not background_agent.executor.job_store.get_running_jobs()
            assert not background_agent.executor.job_store.get_pending_jobs()
            assert background_agent.has_pending_mid_turn_inputs
            await finalize(*args, **kwargs)
            background_agent.pause()

        try:
            await background_agent.run("start background echo")
            with monkeypatch.context() as late_result:
                late_result.setattr(
                    background_agent.executor, "_on_complete", record_completion
                )
                late_result.setattr(
                    background_agent,
                    "_finalize_processing",
                    finish_with_undelivered_result,
                )
                await background_agent.run("finish this turn before delivering echo")
            assert "echoed: late-checkpoint-result" not in str(
                background_agent.controller.conversation.snapshot_messages()
            )
        finally:
            background.release.set()
            await background_agent.stop()
            background_store.close(update_status=False)
        resumed_llm = ScriptedLLM(["continued after late completion"])
        resumed, reopened = await resume_agent_async(
            background_path,
            llm=resumed_llm,
            input_module=NoneInput(),
            output_module=NoneOutput(),
        )
        try:
            restored = resumed.controller.conversation.snapshot_messages()
            assert "echoed: late-checkpoint-result" in str(restored)
            assert reopened._resume_point is None
            resumed.add_tool(_EchoTool())
            await resumed.start()
            await resumed.run("continue after late completion")
            assert "echoed: late-checkpoint-result" in str(resumed_llm.last_messages)
            assert (resumed._turn_index, resumed._branch_id) == (3, 1)
            resumed.set_tool_enabled("echo", False)
        finally:
            await resumed.stop()
            reopened.close(update_status=False)

        # A tool turned off before a restart is off after it: hidden from
        # the model, a call refused with a tool error, and back on demand.
        switch_llm = ScriptedLLM(
            [
                "[/echo]while off[echo/]",
                "the echo tool is off",
                "[/echo]back on[echo/]",
                "the echo tool ran again",
            ]
        )
        switched, switched_store = await resume_agent_async(
            background_path,
            llm=switch_llm,
            input_module=NoneInput(),
            output_module=NoneOutput(),
        )
        try:
            assert switched.disabled_tools == frozenset({"echo"})
            switched.add_tool(_EchoTool())
            assert switched.is_tool_enabled("echo") is False
            await switched.start()
            await switched.run("call echo while it is off")
            refusal = str(switch_llm.call_log[1])
            assert "The user turned 'echo' off" in refusal
            assert "echoed: while off" not in refusal
            assert switched.set_tool_enabled("echo", True) is True
            assert switched_store.state["plain:disabled_tools"] == "[]"
            await switched.run("call echo again")
            assert "echoed: back on" in str(switch_llm.last_messages)
        finally:
            await switched.stop()
            switched_store.close(update_status=False)

        peer_path = tmp_path / "peer-resume.kohakutr"
        peer_store = _new_store(peer_path, config_path=config_path, agents=["scribe"])
        peer_messages = [
            {"role": "system", "content": "Preserve the peer workspace."},
            {
                "role": "assistant",
                "content": "[Previous context summary (compact round 1)] earlier peer work",
                "metadata": {"compact_summary": True},
            },
            {
                "role": "user",
                "content": "peer export task",
                "metadata": {"turn_index": 0, "branch_id": 0, "origin_known": True},
            },
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "provider-bg",
                        "type": "function",
                        "function": {"name": "bash", "arguments": "{}"},
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": "provider-bg",
                "name": "bash",
                "content": "[bash] Running in background — task delegated.",
                "metadata": {"job_id": "bg", "tool_result_phase": "pending"},
            },
            {
                "role": "user",
                "content": "resume after restart",
                "metadata": {"turn_index": 1, "branch_id": 1},
            },
            {"role": "assistant", "content": "latest export changes"},
        ]
        try:
            peer_store.append_event(
                "scribe",
                "tool_call",
                {
                    "name": "bash",
                    "call_id": "bg",
                    "tool_call_id": "provider-bg",
                    "args": {},
                },
            )
            peer_store.append_event(
                "scribe",
                "tool_result",
                {
                    "name": "bash",
                    "call_id": "bg",
                    "output": "export test failed",
                    "exit_code": 1,
                },
            )
            peer_store.append_event(
                "scribe",
                "user_message",
                {"content": "resume after restart"},
                turn_index=1,
                branch_id=1,
                parent_branch_path=[],
            )
            peer_store.append_event(
                "scribe",
                "assistant_message",
                {"content": "latest export changes"},
                turn_index=1,
                branch_id=1,
                parent_branch_path=[],
            )
            peer_store.save_branch_snapshot(
                "scribe",
                peer_messages,
                branch={"turn_index": 1, "branch_id": 1, "parent_branch_path": []},
                watermark=peer_store.max_event_id("scribe"),
                compact_state={"compact_count": 1, "last_compact_time": 0.0},
            )
        finally:
            peer_store.close(update_status=False)
        for cycle in range(2):
            peer_agent, peer_store = await resume_agent_async(
                peer_path, llm=ScriptedLLM(["continued peer work"])
            )
            try:
                messages = peer_agent.controller.conversation.to_messages(
                    include_metadata=True
                )
                contents = [m.get("content") for m in messages]
                assert "peer export task" in contents
                assert "latest export changes" in contents
                assert peer_messages[1]["content"] in contents
                settled = [
                    m
                    for m in messages
                    if m.get("role") == "tool"
                    and m.get("tool_call_id") == "provider-bg"
                ]
                assert len(settled) == 1
                assert settled[0]["content"] == (
                    "Error: Tool exited with code 1\nexport test failed"
                )
                assert settled[0]["metadata"]["tool_result_phase"] == "final"
                await peer_agent.start()
                assert peer_agent.compact_manager._compact_count == 1
                if cycle == 0:
                    result = await peer_agent.run(
                        "continue without re-running export", timeout=10
                    )
                    assert result.text == "continued peer work"
                else:
                    assert "continued peer work" in contents
                assert (
                    len(
                        [
                            e
                            for e in peer_store.get_events("scribe")
                            if e["type"] == "tool_call" and e.get("call_id") == "bg"
                        ]
                    )
                    == 1
                )
            finally:
                await peer_agent.stop()
                peer_store.close(update_status=False)

        # ---- a process killed mid-turn resumes its compacted context ----
        for crowded_round, stall_at in ((19, 20), (20, 22), (20, 30)):
            live_path = tmp_path / f"long-{stall_at}.kohakutr"
            killed_path = tmp_path / f"killed-{stall_at}.kohakutr"
            long_store = _new_store(live_path, config_path=config_path, agents=["long"])
            config = AgentConfig(
                name="long",
                tools=[],
                plugins=[],
                tool_format="native",
                compact={
                    "max_tokens": 10_000,
                    "keep_recent_turns": 2,
                    "cooldown_seconds": 0,
                },
            )
            long_agent = Agent(
                config, llm=_LongTurnLLM(crowded_round), pwd=str(tmp_path)
            )
            stalling = _StallingEcho(stall_at)
            long_agent.registry.register_tool(stalling)
            long_agent.executor.register_tool(stalling)
            long_agent.attach_session_store(long_store)
            await long_agent.start()
            long_agent.compact_manager._llm = ScriptedLLM(["LONG TURN SUMMARY"])
            turn = asyncio.create_task(long_agent.run("the long task"))
            try:
                await asyncio.wait_for(stalling.stalled.wait(), 20)
                await long_agent.compact_manager.wait_for_current()
                await long_agent._session_output.drain()
                assert long_agent.compact_manager._compact_count == 1
                live = long_agent.controller.conversation.to_messages(
                    preserve_pending_tail=True
                )
                await long_store.run(long_store._flush_events_cache)
                with (
                    closing(sqlite3.connect(live_path)) as source,
                    closing(sqlite3.connect(killed_path)) as target,
                ):
                    source.backup(target)
            finally:
                turn.cancel()
                await asyncio.gather(turn, return_exceptions=True)
                await long_agent.stop()
                long_store.close(update_status=False)
            killed_store = SessionStore(killed_path)
            try:
                revived = Agent(config, llm=ScriptedLLM(["ok"]), pwd=str(tmp_path))
                _resume_mod.inject_saved_state(revived, killed_store, "long")
                resumed = revived.controller.conversation.to_messages(
                    preserve_pending_tail=True
                )
                assert "LONG TURN SUMMARY" in resumed[1]["content"]
                assert resumed[1 : len(live)] == live[1:]
                assert [m["tool_call_id"] for m in resumed[len(live) :]] in (
                    [],
                    [f"c{stall_at}"],
                )
            finally:
                killed_store.close(update_status=False)

    async def test_memory_index_and_search_finds_exact_turn(
        self, patched_llm, tmp_path, monkeypatch
    ):
        """Run an agent, then index + search its session memory.

        Mirrors ``studio/sessions/search/search.py``: open the store,
        build a ``HistoryIndex`` over an embedder, ``index_events`` per
        agent, then ``search``. Asserts the EXACT recorded user turn is
        the top hit for both FTS and semantic modes.
        """
        config_dir = tmp_path / "creature"
        config_path = _write_agent_config(config_dir, name="seeker")
        session_path = tmp_path / "seeker.kohakutr.v2"

        store = _new_store(session_path, config_path=config_path, agents=["seeker"])
        store.state["embedding_config"] = {"provider": "model2vec", "model": "old"}
        patched_llm["script"] = [
            "I will note the authentication subsystem.",
            "Understood, the database migration is scheduled.",
        ]
        agent = Agent.from_path(config_path)
        echo = _EchoTool()
        agent.registry.register_tool(echo)
        agent.executor.register_tool(echo)
        agent.attach_session_store(store)
        await agent.start()
        try:
            await agent._process_event(
                create_user_input_event("the authentication subsystem has a bug")
            )
            await agent._process_event(
                create_user_input_event("plan the database migration carefully")
            )
        finally:
            await agent.stop()

        store.flush()
        events = store.get_events("seeker")

        # FTS keyword search (always available).
        fts_memory = HistoryIndex(str(session_path), embedder=None)
        indexed = fts_memory.index_events("seeker", events)
        assert indexed > 0
        fts_hits = fts_memory.search("authentication", mode="fts", k=5)
        assert fts_hits, "FTS search returned nothing"
        assert fts_hits[0].content == "the authentication subsystem has a bug"
        assert fts_hits[0].block_type == "user"
        # Re-indexing the same events is a no-op — the indexed counter
        # already covers them, so no duplicate blocks land.
        assert fts_memory.index_events("seeker", events) == 0
        # FTS-only memory reports no vector index.
        assert not read_entry_from_disk(session_path).has_vector_index
        fts_stats = fts_memory.get_stats()
        assert fts_stats["has_vectors"] is False
        assert fts_stats["vec_blocks"] == 0
        assert fts_stats["fts_blocks"] == indexed

        # Semantic search over the deterministic embedder. The exact
        # phrase embeds to the exact stored vector → top hit is itself.
        sem_memory = HistoryIndex(str(session_path), embedder=_HashEmbedder())
        sem_memory.index_events("seeker", events)
        assert sem_memory.has_vectors
        sem_hits = sem_memory.search(
            "plan the database migration carefully", mode="semantic", k=5
        )
        assert sem_hits, "semantic search returned nothing"
        assert sem_hits[0].content == "plan the database migration carefully"
        # The vector index now carries one block per indexed FTS block.
        sem_stats = sem_memory.get_stats()
        assert sem_stats["has_vectors"] is True
        assert sem_stats["dimensions"] == 64
        assert sem_stats["vec_blocks"] == sem_stats["fts_blocks"]

        # Hybrid mode fuses FTS + semantic via reciprocal rank fusion;
        # the exact phrase still rises to the top.
        hybrid_hits = sem_memory.search(
            "the authentication subsystem has a bug", mode="hybrid", k=5
        )
        assert hybrid_hits
        assert hybrid_hits[0].content == "the authentication subsystem has a bug"
        # "auto" mode resolves to hybrid when an embedder is present.
        auto_hits = sem_memory.search("database migration", mode="auto", k=5)
        assert auto_hits
        # Agent-scoped filtering keeps only this agent's blocks.
        scoped = sem_memory.search("authentication", mode="fts", k=5, agent="seeker")
        assert scoped and all(h.agent == "seeker" for h in scoped)
        assert sem_memory.search("authentication", mode="fts", k=5, agent="ghost") == []

        # Preserve the existing mode and reopen contracts before closing for Resume.
        with pytest.raises(ValueError, match="embedding model"):
            fts_memory.search("authentication", mode="semantic")
        assert fts_memory.search("authentication", mode="auto")
        with pytest.raises(ValueError, match="Unknown search mode"):
            fts_memory.search("authentication", mode="not-a-mode")
        vector_count = sem_memory.get_stats()["vec_blocks"]
        sem_memory.close()
        fts_memory.close()
        # The list of saved sessions offers to build the vectors again.
        assert read_entry_from_disk(session_path).has_vector_index
        reopened_mem = HistoryIndex(str(session_path))
        try:
            assert reopened_mem.has_vectors
            assert reopened_mem.get_stats()["vec_blocks"] == vector_count > 0
        finally:
            reopened_mem.close()

        # Resume a nonlatest branch, including an old sibling without explicit ancestry.
        for kind in ("user_input", "user_message"):
            store.append_event(
                "seeker",
                kind,
                {"content": "UNSELECTED_SIBLING_MARKER"},
                turn_index=2,
                branch_id=2,
            )
        store.append_event("seeker", "processing_end", {}, turn_index=2, branch_id=2)
        persist_branch_view(store, "seeker", {1: 1, 2: 1})
        assert try_fast(session_path, eligible=True).reason == "legacy_enrolled"
        store.close()

        patched_llm["script"] = [
            "[/echo]search-target-token[echo/]",
            "RESUMED_BRANCH_REPLY",
            "[/echo]FOLLOWUP_SYNCHRONOUS_TOKEN[echo/]",
            "followup done.",
        ]
        agent2, store = resume_agent(session_path)
        agent2.add_tool(_EchoTool())
        await agent2.start()
        try:
            assert selected_branch_view(agent2)[2] == 1
            assert (await agent2.run("RESUMED_BRANCH_REQUEST")).status == "ok"
            live = await store.run(live_history_for_store, store)

            async def search(query, mode="fts", k=5):
                hits, warning = await live.search(
                    query,
                    names=["seeker"],
                    config={},
                    create_embedder=lambda _: _HashEmbedder(),
                    mode=mode,
                    k=k,
                )
                assert warning is None
                return hits

            for marker in ("RESUMED_BRANCH_REQUEST", "RESUMED_BRANCH_REPLY"):
                assert [h.content for h in await search(marker)] == [marker]
            assert not await search("UNSELECTED_SIBLING_MARKER")
            assert await search("search-target-token")

            # Refresh before a processing cycle with no new user input.
            assert (
                await agent2.run_event(
                    create_tool_complete_event(
                        "earlier-job", "follow-up work", exit_code=0
                    )
                )
            ).status == "ok"
            expected = {
                "[tool:echo] content=FOLLOWUP_SYNCHRONOUS_TOKEN",
                "[result:echo] echoed: FOLLOWUP_SYNCHRONOUS_TOKEN",
            }
            for mode in ("fts", "semantic", "hybrid"):
                hits = await search("FOLLOWUP_SYNCHRONOUS_TOKEN", mode, k=100)
                assert expected <= {h.content for h in hits}
            hits = await live.attach_anchors(
                await search("FOLLOWUP_SYNCHRONOUS_TOKEN"), "FOLLOWUP_SYNCHRONOUS_TOKEN"
            )
            call = next(h for h in hits if h.content.startswith("[tool:echo]"))
            (around,) = await live.surroundings([call], before=1, after=1)
            assert "echoed: FOLLOWUP_SYNCHRONOUS_TOKEN" in around.events[-1].summary
            results, _ = await live.search(
                "FOLLOWUP_SYNCHRONOUS_TOKEN",
                names=["seeker"],
                config={},
                create_embedder=lambda _: _HashEmbedder(),
                wanted=HistoryFilter.of(types=["tool_result"], tool="echo"),
            )
            assert {h.block_type for h in results} == {"tool_result"}
            window = await live.read_context(call.anchor, before=0, after=3)
            assert any(
                e.kind == "tool_result"
                and "echoed: FOLLOWUP_SYNCHRONOUS_TOKEN" in e.content
                for e in window.events
            )
        finally:
            await agent2.stop()
            saved_events = store.get_events("seeker")
            store.close(update_status=False)

        admission = try_fast(session_path, eligible=True)
        assert admission.reason == "ok"
        admission.lease.finish(source_released=True)

        # A same-dimensional replacement uses the normal configuration factory.
        # Negating the old vectors makes the two model spaces incompatible.
        class ReplacementEmbedder(_HashEmbedder):
            def encode(self, texts):
                return -super().encode(texts)

        replacement_config = {
            "provider": "sentence-transformer",
            "model": "replacement",
            "dimensions": _HashEmbedder.dimensions,
        }

        def configured_embedder(config):
            assert config == replacement_config
            return ReplacementEmbedder()

        monkeypatch.setattr(
            "kohakuterrarium.session.search.rebuild.create_embedder",
            configured_embedder,
        )
        rebuilt = await asyncio.to_thread(
            rebuild_history_index,
            session_path,
            vectors="rebuild",
            **replacement_config,
        )
        assert rebuilt.fts_rows == rebuilt.vector_rows > 0
        for path in (session_path, rebuilt.backup):
            reader = SessionStore.open_readonly(path)
            try:
                assert reader.get_events("seeker") == saved_events
            finally:
                reader.close()
        store = SessionStore(session_path)
        try:
            # Verify the persisted index before any live refresh can repair it.
            saved_config = store.state["embedding_config"]
            index = history_beside(
                session_path, store, configured_embedder(saved_config)
            )
            try:
                for mode in ("fts", "semantic", "hybrid"):
                    hits = index.search("RESUMED_BRANCH_REPLY", mode=mode)
                    assert hits[0].content == "RESUMED_BRANCH_REPLY"
                assert not index.search("UNSELECTED_SIBLING_MARKER", mode="fts")
                assert expected == {
                    h.content
                    for h in index.search("FOLLOWUP_SYNCHRONOUS_TOKEN", mode="fts")
                }
            finally:
                index.close()
            live = await store.run(live_history_for_store, store)
            hits, warning = await live.search(
                "RESUMED_BRANCH_REPLY",
                names=["seeker"],
                config=saved_config,
                create_embedder=configured_embedder,
                mode="semantic",
            )
            assert warning is None and hits[0].content == "RESUMED_BRANCH_REPLY"
            hits = await live.attach_anchors(hits, "RESUMED_BRANCH_REPLY")
            window = await live.read_context(hits[0].anchor, before=0, after=0)
            assert window.events[0].content == "RESUMED_BRANCH_REPLY"
        finally:
            store.close(update_status=False)

    async def test_fork_at_event_copies_lineage(
        self, patched_llm, tmp_path, monkeypatch
    ):
        """Run an agent, then fork its session at a mid-stream event.

        Asserts copy-on-fork lineage: the child is an independent file
        carrying only events ≤ the fork point, a ``lineage.fork`` record
        pointing back at the parent, and the parent records the child in
        ``forked_children``.
        """
        config_dir = tmp_path / "creature"
        config_path = _write_agent_config(config_dir, name="brancher")
        session_path = tmp_path / "brancher.kohakutr.v2"

        store = _new_store(session_path, config_path=config_path, agents=["brancher"])
        patched_llm["script"] = [
            "First response.",
            "Second response.",
            "Third response.",
            "Third response regenerated.",
        ]
        agent = Agent.from_path(config_path)
        agent.attach_session_store(store)

        async def make_picture(body):
            rel = f"canvas_images/{body.hex()}/chart.png"
            store.write_artifact(rel, body)
            await publish_version(
                agent,
                new_version("i_1", "image", "chart.png", rel, media_type="image/png"),
            )

        await agent.start()
        try:
            await agent._process_event(create_user_input_event("turn one"))
            await make_picture(b"before the fork")
            await agent._process_event(create_user_input_event("turn two"))
            await make_picture(b"after the fork")
            await agent._process_event(create_user_input_event("turn three"))
            await agent.regenerate_last_response()
            assert agent.controller.conversation.to_messages()[-1]["content"] == (
                "Third response regenerated."
            )
        finally:
            await agent.stop()

        # Seed the other tables: jobs and sub-agent runs cross into the child
        # verbatim, a channel up to the fork.
        for said, when in (("before the fork", {"ts": 1.0}), ("after the fork", {})):
            store.save_channel_message(
                "team", {"sender": "brancher", "content": said, **when}
            )
        store.save_job("job-fork-1", {"tool": "echo", "status": "completed"})
        run = store.next_subagent_run("brancher", "helper")
        store.save_subagent(
            parent="brancher",
            name="helper",
            run=run,
            meta={"task": "assist", "success": True},
            conv_json='[{"role": "user", "content": "assist"}]',
        )
        store.flush()
        all_events = store.get_events("brancher")
        # Fork at the persisted user message for "turn two".
        turn_two_evt = next(
            e
            for e in all_events
            if e["type"] == "user_message" and e.get("content") == "turn two"
        )
        fork_point_id = turn_two_evt["event_id"]
        assert store.get_event_by_id("brancher", fork_point_id) == turn_two_evt
        events_at_or_before = [e for e in all_events if e["event_id"] <= fork_point_id]

        fork_path = tmp_path / "brancher-fork.kohakutr.v2"
        parent_session_id = store.session_id
        child = store.fork(str(fork_path), at_event_id=fork_point_id, name="my-fork")
        try:
            # Child is a real, independent file.
            assert fork_path.exists()
            assert child.path == str(fork_path)
            # The child has the pearl as it was at the fork, content included.
            (pearl,) = list_pearls(child, "brancher")
            (version,) = pearl["versions"]
            found = find_version(child, "brancher", "i_1", version["version_id"])
            assert version_content(child, found[1]) == b"before the fork"
            (parents,) = list_pearls(store, "brancher")
            assert len(parents["versions"]) == 2
            # Child carries exactly the events ≤ fork point — nothing after.
            child_events = child.get_events("brancher")
            assert [e["event_id"] for e in child_events] == [
                e["event_id"] for e in events_at_or_before
            ]
            for event in child_events:
                assert child.get_event_by_id("brancher", event["event_id"]) == event
            assert child.get_event_by_id("brancher", all_events[-1]["event_id"]) is None
            child_max = max(e["event_id"] for e in child_events)
            assert child_max == fork_point_id
            parent_max = max(e["event_id"] for e in all_events)
            assert parent_max > fork_point_id  # parent still has turn three
            # Lineage points back at the parent at the right event.
            child_meta = child.load_meta()
            lineage = child_meta["lineage"]["fork"]
            assert lineage["fork_point"] == fork_point_id
            assert lineage["parent_session_id"] == parent_session_id
            assert lineage["fork_mutation"] is None
            assert child_meta["name"] == "my-fork"
            # Child got a fresh, distinct session id.
            child_session_id = child_meta["session_id"]
            assert child_session_id != parent_session_id
            # The child's counters were re-derived so it can append.
            assert [m["content"] for m in child.get_channel_messages("team")] == [
                "before the fork"
            ]
            assert child.load_job("job-fork-1")["status"] == "completed"
            assert child.load_subagent_meta("brancher", "helper", 0)["success"] is True
            assert child.next_subagent_run("brancher", "helper") == 1
            # forked_children is parent-local bookkeeping — it does NOT
            # cross into the child.
            assert "forked_children" not in child_meta
        finally:
            child.close()

        # Parent records the child in forked_children.
        children = store.load_meta()["forked_children"]
        assert len(children) == 1
        assert children[0]["session_id"] == child_session_id
        assert children[0]["fork_point"] == fork_point_id

        # Fork with a ``mutate`` callable: the fork-point event is
        # rewritten before it lands in the child.
        def redact(event: dict) -> dict:
            event = dict(event)
            event["content"] = "[redacted]"
            return event

        mutated_path = tmp_path / "brancher-redacted.kohakutr.v2"
        mutated_child = store.fork(
            str(mutated_path), at_event_id=fork_point_id, mutate=redact
        )
        try:
            mutated_events = mutated_child.get_events("brancher")
            fork_evt = next(e for e in mutated_events if e["event_id"] == fork_point_id)
            assert fork_evt["content"] == "[redacted]"
            assert mutated_child.load_meta()["lineage"]["fork"]["fork_mutation"] == (
                "redact"
            )
        finally:
            mutated_child.close()

        for child_path, expected_users in (
            (fork_path, ["turn one", "turn two"]),
            (mutated_path, ["turn one", "[redacted]"]),
        ):
            provider = ScriptedLLM(["Fork continuation response."])
            resumed, resumed_store = resume_agent(
                child_path, io_mode="plain", llm=provider
            )
            try:
                assert [
                    message["content"]
                    for message in resumed.controller.conversation.to_messages()
                    if message["role"] == "user"
                ] == expected_users
                await resumed.start()
                await resumed.inject_input(
                    "child continuation", branch_view=selected_branch_view(resumed)
                )
                assert provider.last_user_message == "child continuation"
            finally:
                await resumed.stop()
                resumed_store.close()
            restored, restored_store = resume_agent(
                child_path, io_mode="plain", llm=ScriptedLLM([])
            )
            try:
                assert [
                    message["content"]
                    for message in restored.controller.conversation.to_messages()
                    if message["role"] == "user"
                ] == [*expected_users, "child continuation"]
            finally:
                restored_store.close()

        # A fork from before the user deleted a pearl has neither it nor its files.
        delete_saved_pearl(store, "brancher", "i_1")
        late_path = str(tmp_path / "late-fork.kohakutr.v2")
        late = store.fork(late_path, at_event_id=fork_point_id)
        assert list_pearls(late, "brancher") == []
        late.close()
        child = SessionStore.open_readonly(fork_path)
        (kept,) = list_pearls(child, "brancher")
        assert version_content(child, kept["versions"][-1]) == b"before the fork"
        child.close()

        # Forking onto an existing path is refused (no silent overwrite).
        with pytest.raises(FileExistsError):
            store.fork(str(fork_path), at_event_id=fork_point_id)
        # event_id 0 is invalid — event ids start at 1.
        with pytest.raises(ValueError):
            store.fork(str(tmp_path / "bad.kohakutr.v2"), at_event_id=0)
        # No event at-or-before a too-low-but-valid id → refuse, don't
        # produce an empty child. event_id 1 always exists here, so use
        # a fork point above the range only when nothing matches: pick a
        # brand-new store with a single event and fork below it instead.
        empty_src_path = tmp_path / "emptyish.kohakutr.v2"
        empty_src = _new_store(
            empty_src_path, config_path=config_path, agents=["brancher"]
        )
        empty_src.append_event("brancher", "user_message", {"content": "only one"})
        empty_src.flush()
        # at_event_id is global; event 1 here may not be id 1 (counters
        # are global across stores in one process is NOT the case —
        # each store has its own). The lone event has the lowest id, so
        # forking at id-1-below-it finds nothing.
        lone_id = empty_src.get_events("brancher")[0]["event_id"]
        if lone_id > 1:
            with pytest.raises(ValueError, match="No events found"):
                empty_src.fork(
                    str(tmp_path / "void.kohakutr.v2"), at_event_id=lone_id - 1
                )
        empty_src.close()

        # A mutate callable that RAISES is wrapped into a RuntimeError —
        # the partial child file is cleaned up, not left half-written.
        listed_meanwhile = []

        def boom(event: dict) -> dict:
            listed_meanwhile.extend(all_session_files(tmp_path))
            raise RuntimeError("mutator blew up")

        boom_path = tmp_path / "brancher-boom.kohakutr.v2"
        before = sorted(tmp_path.iterdir())
        with pytest.raises(RuntimeError, match="mutate callable raised"):
            store.fork(str(boom_path), at_event_id=fork_point_id, mutate=boom)
        # Half a fork is no session, also when KT ends in the middle of it.
        assert session_path in listed_meanwhile and boom_path not in listed_meanwhile
        assert sorted(tmp_path.iterdir()) == before

        # A mutate callable that returns a NON-dict is a TypeError, and
        # again leaves no partial file behind.
        def wrong_type(event: dict) -> str:
            return "not a dict"

        badtype_path = tmp_path / "brancher-badtype.kohakutr.v2"
        with pytest.raises(TypeError, match="must return a dict or None"):
            store.fork(str(badtype_path), at_event_id=fork_point_id, mutate=wrong_type)
        assert not badtype_path.exists()

        # Binary artifacts written to the parent are shallow-copied into
        # the child's own artifacts dir on fork.
        store.write_artifact("note.txt", b"forked artifact bytes")
        art_fork_path = tmp_path / "brancher-with-art.kohakutr.v2"
        art_child = store.fork(str(art_fork_path), at_event_id=fork_point_id)
        try:
            child_art = art_child.artifacts_dir / "note.txt"
            assert child_art.exists()
            assert child_art.read_bytes() == b"forked artifact bytes"
        finally:
            art_child.close()

        # Forking across a still-running job is unstable: append an
        # unclosed tool_call, then declare its id pending.
        _key, open_call_id = store.append_event(
            "brancher",
            "tool_call",
            {"name": "slow", "call_id": "pending-tool"},
        )
        store.flush()
        with pytest.raises(ForkNotStableError):
            store.fork(
                str(tmp_path / "unstable.kohakutr.v2"),
                at_event_id=open_call_id,
                pending_job_ids={"pending-tool"},
            )
        store.close()

    async def test_forked_session_resumes_at_fork_point(self, patched_llm, tmp_path):
        """A resumed fork must NOT replay turns after the fork point.

        Same fork workflow as above, but here we resume the forked file
        and assert its conversation stops exactly at the fork point.

        Regression guard for B-session-2 (FIXED): ``store.fork`` used to
        copy the parent's ``conversation`` snapshot and ``snapshot_event_id``
        verbatim — the child's event log was correctly truncated, but the
        stale snapshot still held post-fork turns and its
        ``snapshot_event_id`` outranked the child's last event, so
        ``resume_agent`` trusted the snapshot and replayed cut turns. The
        fix: fork no longer copies the conversation snapshot and strips
        ``snapshot_event_id`` from the child's state, so resume replays
        from the truncated event log.
        """
        config_dir = tmp_path / "creature"
        config_path = _write_agent_config(config_dir, name="brancher")
        for name in ("muted", "steady", "tuned"):
            _install_kt_skill(name)
        session_path = tmp_path / "brancher.kohakutr.v2"

        store = _new_store(session_path, config_path=config_path, agents=["brancher"])
        patched_llm["script"] = ["First.", "Second.", "Third."]
        agent = Agent.from_path(config_path)
        agent.attach_session_store(store)
        await agent.start()
        try:
            pin_message(agent, "persona", "user", "PINNED-PERSONA")
            await agent._process_event(create_user_input_event("turn one"))
            await agent._process_event(create_user_input_event("turn two"))
            await agent._process_event(create_user_input_event("turn three"))
        finally:
            await agent.stop()

        store.flush()
        all_events = store.get_events("brancher")
        turn_two_evt = next(
            e
            for e in all_events
            if e["type"] == "user_input" and e.get("content") == "turn two"
        )

        # Synthesize a regenerated branch of turn 2 and a follow-up turn 3
        # under it, so the history helpers have a real multi-branch
        # stream to resolve. branch_id=2 is the regen; branch 1 is the
        # original recorded by the agent.
        store.append_event(
            "brancher",
            "user_message",
            {"content": "turn two"},
            turn_index=2,
            branch_id=2,
        )
        store.append_event(
            "brancher",
            "text_chunk",
            {"content": "Second response, regenerated.", "chunk_seq": 0},
            turn_index=2,
            branch_id=2,
        )
        store.append_event(
            "brancher",
            "user_message",
            {"content": "turn three on regen"},
            turn_index=3,
            branch_id=2,
            parent_branch_path=[(2, 2)],
        )
        store.append_event(
            "brancher",
            "text_chunk",
            {"content": "Third response under regen.", "chunk_seq": 0},
            turn_index=3,
            branch_id=2,
            parent_branch_path=[(2, 2)],
        )
        store.flush()
        branched_events = store.get_events("brancher")

        # collect_branch_metadata sees both branches of turn 2.
        branch_meta = collect_branch_metadata(branched_events)
        assert branch_meta[2]["branches"] == [1, 2]
        assert branch_meta[2]["latest_branch"] == 2
        # collect_user_groups buckets the two turn-2 branches by their
        # user_message content. Both say "turn two" → one group.
        groups = collect_user_groups(branched_events)
        assert len(groups[2]["groups"]) == 1
        assert groups[2]["groups"][0]["content"] == "turn two"
        # Default replay follows the latest branch at every level.
        default_msgs = replay_conversation(branched_events)
        default_users = [m["content"] for m in default_msgs if m.get("role") == "user"]
        assert "turn three on regen" in default_users
        # Pinning turn 2 back to branch 1 hides the regen subtree —
        # turn 3's only branch lives under (2, 2), so it disappears.
        pinned_msgs = replay_conversation(branched_events, branch_view={2: 1})
        pinned_users = [m["content"] for m in pinned_msgs if m.get("role") == "user"]
        assert "turn three on regen" not in pinned_users
        assert "turn two" in pinned_users

        fork_path = tmp_path / "brancher-fork.kohakutr.v2"
        child = store.fork(str(fork_path), at_event_id=turn_two_evt["event_id"])
        child.close()
        store.close()

        patched_llm["script"] = ["Continued on the regenerated lineage."]
        resumed, resumed_store = resume_agent(session_path)
        try:
            resumed_messages = resumed.controller.conversation.to_messages()
            assert [m["content"] for m in resumed_messages if m["role"] == "user"] == (
                default_users
            )
            assert resumed._turn_index == 3
            assert resumed._branch_id == 2
            prefix = copy.deepcopy(resumed_messages)
            await resumed.start()
            try:
                await resumed._process_event(
                    create_user_input_event("continue selected lineage")
                )
                continued = resumed.controller.conversation.to_messages()
                assert continued[: len(prefix)] == prefix
                assert continued[-2:] == [
                    {"role": "user", "content": "continue selected lineage"},
                    {
                        "role": "assistant",
                        "content": "Continued on the regenerated lineage.",
                    },
                ]
                continuation = next(
                    event
                    for event in resumed_store.get_events("brancher")
                    if event.get("type") == "user_input"
                    and event.get("content") == "continue selected lineage"
                )
                assert continuation["turn_index"] == 4
                assert dict(continuation["parent_branch_path"])[2] == 2
                assert dict(continuation["parent_branch_path"])[3] == 2
            finally:
                await resumed.stop()
        finally:
            resumed_store.close()

        # Skill toggles and prompt additions come back on resume, and the prompt
        # lists only the skills that are on now.
        patched_llm["script"] = ["Noted."]
        cold_again, cold_store = resume_agent(session_path)
        try:
            assert cold_again.controller.conversation.to_messages() == continued
            assert cold_again._turn_index == 4
            await cold_again.start()
            cold_again.update_system_prompt("Text added while running.")
            cold_again.skills.disable("muted")
            cold_again.skills.disable("tuned")
            await cold_again._process_event(create_user_input_event("note it"))
            toggled = cold_again.controller.conversation.to_messages()
            told = cold_again.llm.last_messages[-1]["content"]
            assert "Text added while running." in told and told.endswith("note it")
            assert toggled[0] == continued[0]
            await cold_again.stop()
        finally:
            cold_store.close()

        patched_llm["script"] = ["Continued on the original lineage."]
        skills_off, skills_store = resume_agent(session_path)
        try:
            kept = skills_off.controller.conversation.to_messages()
            assert kept[1:] == toggled[1:]
            assert "`tuned`" in toggled[0]["content"]
            assert kept[0] == toggled[0]
            holds = skills_off.get_system_prompt()
            assert "`muted`" not in holds and "`tuned`" not in holds
            assert "`steady`" in holds
            assert holds.endswith("Text added while running.")
            assert skills_off.skills.get("muted").enabled is False
            assert skills_off.skills.get("steady").enabled is True
            assert skills_off.skills.get("tuned").enabled is False
            # /branch goes back to the original turn 2; new input continues there.
            await skills_off.start()
            try:
                switched = await skills_off._try_slash_command_text("/branch 2 1")
                assert not switched.error
                await skills_off._process_event(
                    create_user_input_event("continue original lineage")
                )
                original = skills_off.controller.conversation.to_messages()
            finally:
                await skills_off.stop()
        finally:
            skills_store.close()
        original_users = [m["content"] for m in original if m["role"] == "user"]
        assert original_users[-1] == "continue original lineage"
        assert "turn three on regen" not in original_users
        assert "continue selected lineage" not in original_users
        assert "note it" not in original_users

        # The chosen lineage and the message sent on it survive a reopen.
        original_again, original_store = resume_agent(session_path)
        try:
            assert original_again.controller.conversation.to_messages() == original
        finally:
            original_store.close()

        forked_agent, forked_store = resume_agent(fork_path)
        try:
            forked_users = [
                m["content"]
                for m in forked_agent.controller.conversation.to_messages()
                if m.get("role") == "user"
            ]
            # The fork was cut at "turn two" — "turn three" must be gone.
            assert "turn three" not in forked_users
            # Resume restored the agent's turn/branch counters from the
            # truncated event log — the leaf is turn 2, branch 1.
            assert forked_agent._turn_index == 2
            assert forked_agent._branch_id == 1
            # The fork carries the pin once, outside its replayed history.
            assert [k for k, _ in forked_agent.controller.pinned.pinned()] == [
                "persona"
            ]
            assert "PINNED-PERSONA" not in str(
                forked_agent.controller.conversation.to_messages()
            )
        finally:
            forked_store.close()

        # normalize_resumable_events synthesizes an interrupted result
        # for a tool_call with no matching tool_result.
        unfinished = [
            {"type": "tool_call", "name": "slow", "call_id": "c-open", "event_id": 1},
            {"type": "user_message", "content": "hi", "event_id": 2},
        ]
        normalized = normalize_resumable_events(unfinished)
        synth = [e for e in normalized if e.get("_synthetic_resume")]
        assert len(synth) == 1
        assert synth[0]["type"] == "tool_result"
        assert synth[0]["interrupted"] is True
        # When the job id is declared live, no synthetic event is added.
        still_live = normalize_resumable_events(unfinished, live_job_ids={"c-open"})
        assert not [e for e in still_live if e.get("_synthetic_resume")]

    async def test_v1_to_v2_migration_round_trip(
        self, patched_llm, tmp_path, monkeypatch
    ):
        """Write a v1-format session, migrate it, resume from the result.

        ``ensure_latest_version`` discovers the bare v1 file, runs the
        ``v1_to_v2`` migrator (event-log driven), and returns the
        ``.v2`` path. The original v1 file is preserved untouched; the
        resumed agent's conversation reflects the v1 history.
        """
        config_dir = tmp_path / "creature"
        config_path = _write_agent_config(config_dir, name="legacy")
        # v1 uses the bare ``.kohakutr`` path (no version suffix).
        v1_path = tmp_path / "legacy.kohakutr"

        # Build a v1 store: format_version 1, observability-style event
        # log (user_input + text + tool_call/tool_result), no v2
        # state-bearing events. This is what an old framework wrote.
        v1 = SessionStore(str(v1_path))
        v1.meta["format_version"] = 1
        v1.init_meta(
            session_id="legacy",
            config_type="agent",
            config_path=config_path,
            pwd=str(tmp_path),
            agents=["legacy"],
        )
        # init_meta stamps the current FORMAT_VERSION; force v1 back.
        v1.meta["format_version"] = 1
        v1.append_event("legacy", "user_input", {"content": "old question one"})
        v1.append_event("legacy", "text", {"content": "old answer one"})
        v1.append_event("legacy", "user_input", {"content": "old question two"})
        v1.append_event(
            "legacy", "tool_call", {"name": "echo", "call_id": "c1", "args": {}}
        )
        v1.append_event(
            "legacy",
            "tool_result",
            {"name": "echo", "call_id": "c1", "output": "old tool output"},
        )
        v1.append_event("legacy", "text", {"content": "old answer two"})
        # v1 also wrote channel / sub-agent / job tables — the migrator
        # must carry every one of these across verbatim.
        v1.save_channel_message(
            "legacy-channel", {"sender": "legacy", "content": "an old channel note"}
        )
        v1.save_job("legacy-job", {"tool": "echo", "status": "completed"})
        v1.save_subagent(
            parent="legacy",
            name="oldhelper",
            run=v1.next_subagent_run("legacy", "oldhelper"),
            meta={"task": "legacy assist", "success": True},
            conv_json='[{"role": "user", "content": "legacy"}]',
        )
        v1.flush()
        v1.close()

        # detect_format_version reads the bare file's stamped version.
        assert detect_format_version(v1_path) == 1
        # discover_versions finds the lone v1 file before migration.
        pre_versions = discover_versions(v1_path)
        assert [v for v, _ in pre_versions] == [1]
        # path_for_version maps the version → on-disk path convention.
        assert path_for_version(v1_path, 1) == v1_path
        assert path_for_version(v1_path, 2) == tmp_path / "legacy.kohakutr.v2"

        # Migrate: ensure_latest_version walks every step to the newest
        # format and leaves the earlier files in place.
        migrated_path = ensure_latest_version(v1_path)
        assert migrated_path != v1_path
        assert migrated_path.exists()
        assert v1_path.exists(), "original v1 file must be preserved"
        assert migrated_path == path_for_version(v1_path, 4)

        # After migration discover_versions sees every step's file; the
        # newest readable one is what ensure_latest_version returned.
        post_versions = dict(discover_versions(v1_path))
        assert set(post_versions) == {1, 2, 4}
        intermediate = SessionStore(str(post_versions[2]), read_only=True)
        try:
            assert intermediate.load_meta()["format_version"] == 2
            v2_events = intermediate.get_events("legacy")
            # A v2 file never names a lineage node.
            assert not any("pbn" in row for row in intermediate.events.raw.values())
        finally:
            intermediate.close()

        # The migrated file is v4 and carries both steps' lineage.
        migrated = SessionStore(str(migrated_path))
        try:
            mmeta = migrated.load_meta()
            assert mmeta["format_version"] == 4
            assert mmeta["migrated_from"]["source_version"] == 2
            assert mmeta["lineage"]["migration"]["previous"]["source_version"] == 1
            assert migrated.get_events("legacy") == v2_events
            # The v1 event log was translated into v2 state-bearing events.
            mtypes = [e["type"] for e in migrated.get_events("legacy")]
            assert "user_message" in mtypes
            assert "text_chunk" in mtypes
            assert "tool_result" in mtypes
            # The non-event tables were carried across by the migrator.
            assert [
                m["content"] for m in migrated.get_channel_messages("legacy-channel")
            ] == ["an old channel note"]
            assert migrated.load_job("legacy-job")["status"] == "completed"
            assert (
                migrated.load_subagent_meta("legacy", "oldhelper", 0)["success"] is True
            )
        finally:
            migrated.close()

        # Migration is idempotent: re-running reuses the existing files
        # rather than rebuilding (or erroring on the existing file).
        assert migrate(v1_path, 2) == post_versions[2]
        re_migrated = migrate(v1_path, 4)
        assert re_migrated == migrated_path
        assert ensure_latest_version(migrated_path) == migrated_path

        # Resume from the bare v1 path: resume_agent migrates internally
        # and rebuilds the agent. The v1 history replays into the
        # conversation.
        resumed_agent, resumed_store = resume_agent(v1_path)
        try:
            messages = resumed_agent.controller.conversation.to_messages()
            users = [m["content"] for m in messages if m.get("role") == "user"]
            assert users == ["old question one", "old question two"]
            # Assistant text from the v1 log survived the migration.
            assistant_text = " ".join(
                str(m.get("content", ""))
                for m in messages
                if m.get("role") == "assistant"
            )
            assert "old answer one" in assistant_text
            assert "old answer two" in assistant_text
            # The migrated tool result is a tool-role message.
            tool_msgs = [m for m in messages if m.get("role") == "tool"]
            assert any(m.get("content") == "old tool output" for m in tool_msgs)
        finally:
            resumed_store.close()

        # Structured events existed before the format marker. Migrating such a
        # recording must preserve the canonical edit target, then permit a real
        # rerun after resume rather than reject colliding event identifiers.
        structured_path = tmp_path / "structured.kohakutr"
        structured = _new_store(
            structured_path, config_path=config_path, agents=["legacy"]
        )
        recording_agent = Agent.from_path(config_path)
        recording_agent.attach_session_store(structured)
        await recording_agent.start()
        try:
            await recording_agent._process_event(create_user_input_event("original"))
        finally:
            await recording_agent.stop()
        recorded = structured.get_events("legacy")
        target = next(event for event in recorded if event["type"] == "user_message")
        del structured.meta["format_version"]
        structured.close()
        restored, restored_store = resume_agent(structured_path)
        try:
            assert restored_store.get_events("legacy") == recorded
            await restored.start()
            assert await restored.edit_and_rerun(
                0,
                "edited after migration",
                target=UserMessageSelector(
                    target["event_id"], target["turn_index"], target["branch_id"]
                ),
            )
            messages = restored.controller.conversation.to_messages()
            assert [m["content"] for m in messages if m["role"] == "user"] == [
                "edited after migration"
            ]
            assert any(m["role"] == "assistant" for m in messages)
        finally:
            await restored.stop()
            restored_store.close()

        # ---- the snapshot-fallback migration path ----
        # A v1 session that never streamed events: its history lives
        # ONLY in the conversation snapshot. The migrator must fall back
        # to synthesizing v2 events from that snapshot.
        snap_v1_path = tmp_path / "snaponly.kohakutr"
        snap_v1 = SessionStore(str(snap_v1_path))
        snap_v1.meta["format_version"] = 1
        snap_v1.init_meta(
            session_id="snaponly",
            config_type="agent",
            config_path=config_path,
            pwd=str(tmp_path),
            agents=["legacy"],
        )
        snap_v1.meta["format_version"] = 1
        snap_v1.save_conversation(
            "legacy",
            [
                {"role": "system", "content": "You are a test scribe."},
                {"role": "user", "content": "snapshot question"},
                {"role": "assistant", "content": "snapshot answer"},
            ],
        )
        snap_v1.flush()
        # This snapshot-only store has NO physical event records, so the
        # shared history pager's initial ``events`` request falls back to
        # the ``snapshot`` stream (contract: ``paged=true`` default events
        # falls back to snapshot when there are no physical events and no
        # cursor/history_id). The snapshot page carries the conversation as
        # ``messages`` with physical ``_history_key`` identity, never as
        # synthetic ``events``.
        fallback = history_page(
            snap_v1,
            "legacy",
            session_id="snaponly",
            stream="events",
            limit=10,
            envelope={"target": "legacy", "session_name": "snaponly"},
        )
        assert fallback["history_page"]["stream"] == "snapshot"
        assert fallback["events"] == []
        assert len(fallback["messages"]) >= 2
        assert all("_history_key" in m for m in fallback["messages"])
        snap_v1.close()

        partial_path = path_for_version(snap_v1_path, 2)
        original_flush, listed_meanwhile = SessionStore.flush, []

        def failed_flush(store):
            if store.meta.get("migrated_from"):
                listed_meanwhile.extend(all_session_files(tmp_path))
                raise OSError("migration output failure")
            return original_flush(store)

        before = snap_v1_path.read_bytes()
        with monkeypatch.context() as cleanup:
            cleanup.setattr(SessionStore, "flush", failed_flush)
            with pytest.raises(RuntimeError, match="migration output failure"):
                ensure_latest_version(snap_v1_path)
        # A kill at that point would not leave half a session as the newest file.
        assert snap_v1_path in listed_meanwhile and partial_path not in listed_meanwhile
        assert not partial_path.exists() and not list(tmp_path.glob(".*.migrating*"))
        snap_migrated_path = ensure_latest_version(snap_v1_path)
        assert snap_v1_path.read_bytes() == before
        assert snap_migrated_path == path_for_version(snap_v1_path, 4)
        snap_migrated = SessionStore(str(snap_migrated_path))
        try:
            # The snapshot was translated into state-bearing events:
            # a system_prompt_set plus the user/assistant exchange.
            stypes = [e["type"] for e in snap_migrated.get_events("legacy")]
            assert "system_prompt_set" in stypes
            assert "user_message" in stypes
            replayed = replay_conversation(snap_migrated.get_events("legacy"))
            assert {"role": "user", "content": "snapshot question"} in replayed
            assert any(
                m.get("role") == "assistant"
                and "snapshot answer" in str(m.get("content", ""))
                for m in replayed
            )
        finally:
            snap_migrated.close()

        # ---- migration registry edge cases ----
        # migration_marker is a parseable ISO-8601 UTC timestamp.
        marker = migration_marker()
        assert marker.endswith("+00:00")
        parsed = datetime.fromisoformat(marker)
        assert parsed.tzinfo is not None
        # migrate() on a non-existent path is FileNotFoundError, not a
        # silent no-op.
        with pytest.raises(FileNotFoundError):
            migrate(tmp_path / "ghost.kohakutr", 2)
        # migrate() on a file ALREADY at/above the target version is an
        # identity no-op — it returns the same path untouched.
        already_v2 = path_for_version(v1_path, 2)
        assert migrate(already_v2, 2) == already_v2
        # ensure_latest_version on a path with NO files on disk returns
        # the input path (caller gets a normal FileNotFound at open).
        absent = tmp_path / "never-existed.kohakutr"
        assert ensure_latest_version(absent) == absent
        # A target version with no registered migrator chain is rejected.
        with pytest.raises((ValueError, RuntimeError)):
            migrate(v1_path, 99)

    @pytest.mark.timeout(180)
    def test_live_store_is_readable_while_it_writes_without_crashing(self, tmp_path):
        """Read a session file through the read view while a live store writes it.

        Runs in a child process: two SQLite library copies on one file used to
        end in a native bus error, which would kill the test run itself. The
        child must finish and must have read the events the store wrote.
        """
        env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
        done = subprocess.run(
            [sys.executable, "-X", "faulthandler", "-m", CHILD, str(tmp_path)],
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert done.returncode == 0, done.stderr[-1500:]
        marker, _, seen = done.stdout.strip().rpartition(" ")
        assert marker == "LIVE-STORE-OK"
        assert int(seen) > 0
