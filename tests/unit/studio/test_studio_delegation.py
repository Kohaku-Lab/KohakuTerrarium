"""Behavior tests for :class:`Studio`'s delegation forwarders.

``studio.py`` is a thin organizational facade — every namespace method
forwards to a real ``studio.<sub>.*`` function with the studio's
``TerrariumService`` threaded through. These tests drive a *real*
``Terrarium`` engine (via ``TestTerrariumBuilder``) and assert the
*observable effect* of the forward — a streamed response, a stopped
engine, a wiring list reflecting real topology — not a mock call count.

These also act as regression guards for B-studio-1..4 (sync/async
forwarder mismatches), now fixed — see ``temp/BUGS.md``. Each test
below would have caught the corresponding bug: a coroutine leaking
where a value was documented, or a non-iterable where the docstring
promised ``async for``.
"""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.studio.studio import Studio
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder


@pytest.fixture
async def studio_engine():
    """A real Studio over a real two-creature engine, alice scripted."""
    engine = await (
        TestTerrariumBuilder()
        .with_creature("alice", responses=["hello-from-alice"])
        .with_creature("bob")
        .build()
    )
    s = Studio(engine=engine)
    try:
        yield s, engine
    finally:
        await engine.shutdown()


# ── sessions.chat.chat — real streamed response ────────────────


class TestSessionsChatForward:
    async def test_chat_is_directly_iterable_per_docstring(self, studio_engine):
        # Regression guard for B-studio-4: the Studio + _SessionsChat
        # docstrings advertise ``async for chunk in chat(...)`` with NO
        # await. ``chat`` must therefore return an AsyncIterator directly,
        # not a coroutine — a coroutine would raise TypeError on async-for.
        s, engine = studio_engine
        gid = engine.get_creature("alice").graph_id
        chunks = [c async for c in s.sessions.chat.chat(gid, "alice", "hi")]
        # The fake agent replays its scripted response through the
        # output pipe — the delegation must surface it verbatim.
        assert "".join(chunks) == "hello-from-alice"


# ── sessions.ctl — async forwarders return values, not coroutines ──


class TestSessionsCtlForward:

    async def test_promote_job_awaits_and_returns_a_bool(self, studio_engine):
        # Regression guard for B-studio-2: promote_job must be awaited and
        # yield the documented bool, not an un-awaited coroutine.
        s, engine = studio_engine
        agent = engine.get_creature("alice").agent
        # The real promote chain calls ``agent._promote_handle(job_id)``;
        # an unknown id resolves to a falsy handle → False.
        agent._promote_handle = lambda job_id: None
        gid = engine.get_creature("alice").graph_id
        result = await s.sessions.ctl.promote_job(gid, "alice", "no-such-job")
        assert not asyncio.iscoroutine(result)
        assert result is False


# ── sessions.chat regenerate / edit / rewind / history / branches ──


def _attach_chat_agent(engine, creature_id="alice"):
    """Augment the engine creature's real (fake) agent with the chat-
    control surface, recording forwarded args for observation. Mutating
    the existing agent keeps its lifecycle attrs intact for teardown."""
    agent = engine.get_creature(creature_id).agent
    recorder = SimpleNamespace(
        regenerate_args=None, edit_args=None, rewind_args=None, mutation_policy=None
    )
    agent.conversation_history = [{"role": "user", "content": "hi"}]
    agent.session_store = None

    async def _regen(
        *,
        turn_index=None,
        branch_view=None,
        request_id=None,
        on_busy="reject",
    ):
        recorder.regenerate_args = (turn_index, branch_view, request_id)
        recorder.mutation_policy = (on_busy,)

    async def _edit(
        idx,
        content,
        *,
        turn_index=None,
        user_position=None,
        branch_view=None,
        request_id=None,
        on_busy="reject",
    ):
        recorder.edit_args = (idx, content, request_id)
        recorder.mutation_policy = (on_busy,)
        return True

    async def _rewind(idx):
        recorder.rewind_args = idx

    agent.regenerate_last_response = _regen
    agent.edit_and_rerun = _edit
    agent.rewind_to = _rewind
    return recorder


class TestSessionsChatControlForward:
    async def test_regenerate_reaches_the_agent(self, studio_engine):
        s, engine = studio_engine
        agent = _attach_chat_agent(engine)
        gid = engine.get_creature("alice").graph_id
        result = await s.sessions.chat.regenerate(gid, "alice")
        # The facade preserves the authoritative service metadata.
        assert result["status"] == "completed"
        assert result["request_id"]
        assert agent.regenerate_args == (None, None, result["request_id"])
        # Default on_busy flows through to the agent untouched.
        assert agent.mutation_policy == ("reject",)

    async def test_edit_message_forwards_idx_and_content_and_returns_result(
        self, studio_engine
    ):
        # Successful edits return a ``{status, [turn_index, branch_id]}``
        # dict so the frontend can promote its <N/M> navigator before
        # the post-turn resync. False is reserved for "edit refused".
        s, engine = studio_engine
        agent = _attach_chat_agent(engine)
        gid = engine.get_creature("alice").graph_id
        out = await s.sessions.chat.edit_message(gid, "alice", 0, "edited text")
        assert isinstance(out, dict)
        assert out["status"] == "completed"
        assert out["request_id"]
        assert agent.edit_args == (0, "edited text", out["request_id"])

    async def test_history_surfaces_the_conversation(self, studio_engine):
        s, engine = studio_engine
        _attach_chat_agent(engine)
        gid = engine.get_creature("alice").graph_id
        payload = await s.sessions.chat.history(gid, "alice")
        # The forward returns the live conversation snapshot.
        assert payload["messages"] == [{"role": "user", "content": "hi"}]
        assert payload["creature_id"] == "alice"


# ── sessions.ctl interrupt / cancel_job ────────────────────────


class TestSessionsCtlInterruptForward:
    async def test_interrupt_reaches_the_agent(self, studio_engine):
        s, engine = studio_engine
        agent = engine.get_creature("alice").agent
        interrupted = []
        agent.interrupt = lambda *, send_now: interrupted.append(send_now)
        gid = engine.get_creature("alice").graph_id
        await s.sessions.ctl.interrupt(gid, "alice")
        await s.sessions.ctl.interrupt(gid, "alice", send_now=True)
        assert interrupted == [False, True]


# ── sessions.wire_output / unwire_output — real engine wiring ──


class TestSessionsWireOutputForward:

    async def test_wire_then_unwire_output_sink_round_trips(self, studio_engine):
        from kohakuterrarium.testing.output import OutputRecorder

        s, engine = studio_engine
        sink = OutputRecorder()
        # wire_output_sink attaches the sink as a secondary output and
        # returns its id; unwire_output_sink removes it by that id.
        sink_id = await s.sessions.wire_output_sink("alice", sink)
        assert isinstance(sink_id, str) and sink_id
        agent = engine.get_creature("alice").agent
        assert sink in agent.output_router._secondary_outputs
        removed = await s.sessions.unwire_output_sink("alice", sink_id)
        assert removed is True
        assert sink not in agent.output_router._secondary_outputs


# ── sessions.state.env / working_dir — real workspace helper ───


class TestSessionsStateEnvForward:

    async def test_set_working_dir_forward_updates_via_workspace(
        self, studio_engine, tmp_path
    ):
        s, engine = studio_engine
        agent = engine.get_creature("alice").agent
        recorded = {}

        def _set(new_path):
            recorded["path"] = new_path
            return new_path

        agent.workspace = SimpleNamespace(get=lambda: "/old", set=_set)
        gid = engine.get_creature("alice").graph_id
        out = s.sessions.state.set_working_dir(gid, "alice", str(tmp_path))
        assert out == str(tmp_path)
        assert recorded["path"] == str(tmp_path)


# ── identity.llm default-model get / set ───────────────────────


class TestIdentityLlmDefaultForward:
    async def test_set_default_then_get_default_round_trips(
        self, tmp_path, monkeypatch
    ):
        # Identity stores resolve their on-disk path fresh through
        # ``config_dir()`` / ``KT_CONFIG_DIR``.  Override via env
        # so the save lands in tmp instead of the operator's real
        # ``~/.kohakuterrarium/llm_profiles.yaml``.
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        s = Studio()
        try:
            # Save a profile, set it as default, read the default back.
            s.identity.llm.save_profile("defprofile", "gpt-4o", "openai")
            s.identity.llm.set_default("defprofile")
            assert s.identity.llm.get_default() == "defprofile"
        finally:
            await s.shutdown()


# ── editors.modules.save — real module write ───────────────────


class TestEditorModulesSaveForward:
    def test_save_writes_module_source_to_disk(self, tmp_path):
        s = Studio()
        kind_dir = tmp_path / "tools"
        created = s.editors.modules.scaffold(kind_dir, "tools", "mytool", None)
        # save_module(kind, name, data, *, existing_path, fallback_path).
        # Raw mode writes ``data["raw_source"]`` verbatim.
        new_src = "# edited tool source\n"
        path = s.editors.modules.save(
            "tools",
            "mytool",
            {"mode": "raw", "raw_source": new_src},
            existing_path=created,
            fallback_path=created,
        )
        assert path.read_text(encoding="utf-8") == new_src
