"""Unit tests for :mod:`kohakuterrarium.terrarium.engine.engine`.

We exercise the Terrarium engine using ``TestTerrariumBuilder`` to
populate it with ``_FakeAgent``-backed creatures. No real LLM or
session store is involved.
"""

import asyncio
from types import SimpleNamespace

import pytest

import kohakuterrarium.bootstrap.agent_init as agent_init
from kohakuterrarium.errors import SessionNotResumableError
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.drive.store.store import (
    DriveRepositoryClosedError,
)
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.terrarium import _FakeAgent, TestTerrariumBuilder


async def _wait_true(predicate, *, timeout: float = 5.0) -> None:
    """Yield to the loop until ``predicate()`` holds (barrier-gated async work)."""
    deadline = asyncio.get_running_loop().time() + timeout
    while not predicate():
        if asyncio.get_running_loop().time() > deadline:
            raise AssertionError("condition not met within timeout")
        await asyncio.sleep(0.005)


# ── add_creature / remove_creature ─────────────────────────────


class TestAddRemoveCreature:

    async def test_start_failure_removes_inserted_creature(self):
        t = Terrarium()
        creature = Creature(
            creature_id="alice", name="alice", agent=_FakeAgent("alice")
        )

        async def fail_start():
            raise RuntimeError("start failed")

        creature.agent.start = fail_start
        try:
            with pytest.raises(RuntimeError, match="start failed"):
                await t.add_creature(creature)
            assert t.list_creatures() == []
            assert t.list_graphs() == []
        finally:
            await t.shutdown()

    async def test_session_attach_failure_removes_inserted_creature(self, monkeypatch):
        t = Terrarium()
        creature = Creature(
            creature_id="alice", name="alice", agent=_FakeAgent("alice")
        )

        async def fail_attach(*args, **kwargs):
            raise RuntimeError("attach failed")

        monkeypatch.setattr(
            "kohakuterrarium.terrarium.session.autosession.attach_for_new_creature",
            fail_attach,
        )
        try:
            with pytest.raises(RuntimeError, match="attach failed"):
                await t.add_creature(creature, start=False)
            assert t.list_creatures() == []
            assert t.list_graphs() == []
        finally:
            await t.shutdown()

    async def test_persisted_graph_rejects_duplicate_name_before_add(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        graph_id = t.get_creature("alice").graph_id
        other = await TestTerrariumBuilder().with_creature("alice").build()
        duplicate = other.get_creature("alice")
        duplicate.creature_id = "alice_copy"
        t._session_stores[graph_id] = object()
        try:
            with pytest.raises(
                (SessionNotResumableError, ValueError), match="already contains"
            ):
                await t.add_creature(duplicate, graph=graph_id, start=False)
            assert t.get_graph(graph_id).creature_ids == {"alice"}
        finally:
            t._session_stores.clear()
            await t.shutdown()
            await other.shutdown()

    async def test_add_rejects_duplicate_config_alias_before_mutation(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        other = await TestTerrariumBuilder().with_creature("other").build()
        candidate = other.get_creature("other")
        candidate.config = SimpleNamespace(name="alice")
        graph_id = t.get_creature("alice").graph_id
        try:
            with pytest.raises(ValueError, match="already contains"):
                await t.add_creature(candidate, graph=graph_id, start=False)
            assert t.get_graph(graph_id).creature_ids == {"alice"}
        finally:
            await t.shutdown()
            await other.shutdown()

    async def test_remove_survives_closed_drive_repo(self):
        # A stale drive registry entry can point at an already-closed
        # repository (Windows closes a session-backed repo's sqlite connection
        # with its store after a merge/split). Creature removal must treat
        # that as quiescence and STILL remove the creature from the topology —
        # otherwise a dead node lingers and later splits into its own session.
        t = await TestTerrariumBuilder().with_creature("alice").build()
        try:
            assert "alice" in t

            async def _boom(*_a, **_k):
                raise DriveRepositoryClosedError(
                    "Drive repository is closed; its executor has been shut down"
                )

            t._drive_runtime.on_creature_removed = _boom
            await t.remove_creature("alice")
            assert "alice" not in t
            assert t.list_graphs() == []
        finally:
            await t.shutdown()


# ── connect / disconnect ───────────────────────────────────────


class TestConnectDisconnect:

    async def test_connect_rejects_non_endpoint_duplicate_names(self):
        from kohakuterrarium.terrarium.graph.identity import GraphNameConflictError

        t = await (
            TestTerrariumBuilder()
            .with_creature("left-endpoint")
            .with_creature("left-worker")
            .with_connection("left-endpoint", "left-worker")
            .with_creature("right-endpoint")
            .with_creature("right-worker")
            .with_connection("right-endpoint", "right-worker")
            .with_separate_graphs()
            .build()
        )
        try:
            left_worker = t.get_creature("left-worker")
            right_worker = t.get_creature("right-worker")
            left_worker.name = "worker"
            left_worker.agent.config.name = "worker"
            right_worker.name = "worker"
            right_worker.agent.config.name = "worker"
            with pytest.raises(GraphNameConflictError):
                await t.connect("left-endpoint", "right-endpoint")
            assert (
                t.get_creature("left-endpoint").graph_id
                != t.get_creature("right-endpoint").graph_id
            )
        finally:
            await t.shutdown()

    async def test_connect_rejects_duplicate_creature_config_alias(self):
        t = await (
            TestTerrariumBuilder()
            .with_creature("left")
            .with_creature("right")
            .with_separate_graphs()
            .build()
        )
        right = t.get_creature("right")
        right.config = SimpleNamespace(name="left")
        try:
            with pytest.raises(ValueError, match="already contains"):
                await t.connect("left", "right")
            assert t.get_creature("left").graph_id != right.graph_id
        finally:
            await t.shutdown()


# ── start / stop ───────────────────────────────────────────────


class TestStartStop:

    async def test_wake_starts_only_a_creature_that_is_not_running(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        try:
            alice = t.get_creature("alice")
            assert await t.wake("alice") is False
            assert alice.agent.start_calls == 1
            await t.stop("alice")
            assert alice.status == "stopped"
            assert await t.wake(alice) is True
            assert (alice.status, alice.agent.start_calls) == ("idle", 2)
            alice._input_loop_error = RuntimeError("input loop died")
            alice._running = False
            await alice.agent.stop()
            assert alice.status == "error"
            assert await t.wake("alice") is True
            assert alice.status == "idle"
            await t.shutdown()
            assert await t.wake("alice") is False
            assert alice.status == "stopped"
            async with t:
                assert await t.wake("alice") is True
            await t.remove_creature("alice")
            with pytest.raises(KeyError):
                await t.wake("alice")
        finally:
            await t.shutdown()

    async def test_wake_starts_a_deferred_creature_through_engine_start(self):
        t = Terrarium()
        scheduled = []
        try:
            agent = _FakeAgent(name="late")
            creature = Creature(creature_id="late", name="late", agent=agent)
            await t.add_creature(creature, start=False)
            assert creature.status == "not_started"
            t._drive_runtime = SimpleNamespace(schedule_reconcile=scheduled.append)
            assert await t.wake("late") is True
            assert creature.status == "idle"
            assert scheduled == [creature]
        finally:
            t._drive_runtime = None
            await t.shutdown()

    async def test_parent_link_is_recorded_in_either_add_order(self):
        t = Terrarium()
        try:
            boss = Creature(creature_id="boss", name="boss", agent=_FakeAgent("boss"))
            gid = (await t.add_creature(boss, start=False)).graph_id
            await t.add_creature(
                Creature(creature_id="kid", name="kid", agent=_FakeAgent("kid")),
                graph=gid,
                parent_creature_id="boss",
                start=False,
            )
            # Restore can add a child before its parent; the parent adopts it.
            orphan = Creature(
                creature_id="late_kid", name="late_kid", agent=_FakeAgent("late_kid")
            )
            orphan.parent_creature_id = "late_boss"
            await t.add_creature(orphan, graph=gid, start=False)
            assert t.get_graph(gid).parent_links == {"kid": "boss"}
            await t.add_creature(
                Creature(
                    creature_id="late_boss",
                    name="late_boss",
                    agent=_FakeAgent("late_boss"),
                ),
                graph=gid,
                start=False,
            )
            assert t.get_graph(gid).parent_links == {
                "kid": "boss",
                "late_kid": "late_boss",
            }
            # With no channels, the re-check after a removal keeps exactly the
            # linked pair together and splits boss away.
            await t.remove_creature("kid")
            late_gid = t.get_creature("late_kid").graph_id
            assert t.get_creature("late_boss").graph_id == late_gid
            assert t.get_creature("boss").graph_id != late_gid
        finally:
            await t.shutdown()

    async def test_stop_graph(self):
        t = (
            await TestTerrariumBuilder()
            .with_creature("alice")
            .with_creature("bob")
            .build()
        )
        try:
            gid = t.list_graphs()[0].graph_id
            await t.stop_graph(gid)
            # Both creatures stopped.
            assert t.get_creature("alice").agent.is_running is False
            assert t.get_creature("bob").agent.is_running is False
        finally:
            await t.shutdown()


# ── subscribe ──────────────────────────────────────────────────


class TestSubscribe:

    async def test_add_prebuilt_creature_rejects_build_kwargs(self):
        # Build-time kwargs were silently ignored for pre-built
        # creatures — now a loud error.
        t = Terrarium()
        try:
            pre = Creature(creature_id="pre", name="pre", agent=_FakeAgent(name="pre"))
            with pytest.raises(ValueError, match="pre-built Creature"):
                await t.add_creature(pre, llm="some/selector")
            with pytest.raises(ValueError, match="fallback_llm"):
                await t.add_creature(pre, fallback_llm="some/selector")
            assert "pre" not in t
        finally:
            await t.shutdown()

    async def test_fallback_llm_reaches_a_config_that_names_no_model(
        self, tmp_path, monkeypatch
    ):
        seen = []

        def record(config, llm=None):
            seen.append(llm)
            return ScriptedLLM(["hi"])

        monkeypatch.setattr(agent_init, "create_llm_provider", record)
        (tmp_path / "config.yaml").write_text(
            "name: kid\ninput:\n  type: none\noutput:\n  type: stdout\n",
            encoding="utf-8",
        )
        t = Terrarium()
        try:
            kid = await t.add_creature(
                str(tmp_path), fallback_llm="openai/parent", start=False
            )
            assert seen == ["openai/parent"]
            assert kid.agent._llm_selector == "openai/parent"
        finally:
            await t.shutdown()


# ── add_creature(tools=, plugins=) threading ────────────────────


class TestAddCreatureExtensionInjection:

    async def test_prebuilt_creature_rejects_tools_kwarg(self):
        from kohakuterrarium import tool

        @tool
        def x() -> str:
            """No-op."""
            return ""

        t = await TestTerrariumBuilder().with_creature("alice").build()
        try:
            prebuilt = Creature(
                creature_id="bob",
                name="bob",
                agent=_FakeAgent("bob"),
                graph_id="",
            )
            with pytest.raises(ValueError, match="tools"):
                await t.add_creature(prebuilt, tools=[x])
        finally:
            await t.shutdown()


class TestAttachSessionReplace:
    """Re-attaching a store to a graph closes the previous one, releasing
    its native handles + writer lock (otherwise an autosession-minted,
    writer-locked store leaks its lock and blocks later resume)."""

    async def test_replacing_store_closes_previous_and_frees_lock(self, tmp_path):
        from kohakuterrarium.session.store import SessionStore

        t = Terrarium()
        p = tmp_path / "g.kohakutr"
        first = SessionStore(p, writer_lock=True)
        await t.attach_session("g1", first)

        second = SessionStore(p)  # no lock; replaces the first
        await t.attach_session("g1", second)

        # Previous store closed + dropped from the engine map.
        assert first._closed is True
        assert t._session_stores["g1"] is second

        # The replaced store's writer lock was released: a fresh
        # writer-locked open on the same file now succeeds.
        third = SessionStore(p, writer_lock=True)
        third.close()
        second.close()


# ── Drive runtime (Phase E) ────────────────────────────────────


class TestDriveRuntime:
    """Default-on Drive behavior, explicit opt-out, and shutdown drain."""

    def _enabled(self, **over):
        from kohakuterrarium.terrarium.drive.config import (
            DriveRuntimeConfig,
            default_registrations,
        )

        return dict(
            drive_config=DriveRuntimeConfig(enabled=True, **over),
            drive_registrations=default_registrations(),
        )

    def test_enabled_empty_registrations_rejected_at_construction(self):
        from kohakuterrarium.terrarium.drive.config import DriveRuntimeConfig
        from kohakuterrarium.terrarium.drive.errors import DriveValidationError

        with pytest.raises(DriveValidationError):
            Terrarium(
                drive_config=DriveRuntimeConfig(enabled=True),
                drive_registrations=[],
            )

    async def test_shutdown_drains_before_stopping_creatures(self):
        t = Terrarium(**self._enabled())
        await t.__aenter__()
        c = Creature(creature_id="w", name="w", agent=_FakeAgent(name="w"))
        await t.add_creature(c)
        # Barrier-gated start (design §6.5): wait for the reconcile to start it.
        await _wait_true(lambda: t.drives.manager.dispatcher._task is not None)
        await t.shutdown()
        assert t.drives.manager.dispatcher._task is None

    async def test_reconfigure_on_disabled_engine_raises(self):
        from kohakuterrarium.terrarium.drive.config import DriveRuntimeConfig

        with pytest.raises(RuntimeError):
            Terrarium(
                drive_config=DriveRuntimeConfig(enabled=False)
            ).reconfigure_drives([])

    async def test_from_recipe_keeps_a_quiet_team_in_one_file(self, tmp_path, capsys):
        path = tmp_path / "team.yaml"
        path.write_text(
            "terrarium:\n  creatures:\n"
            "    - {name: a, system_prompt: x}\n    - {name: b, system_prompt: x}\n"
        )
        saved = tmp_path / "team.kohakutr"
        engine = await Terrarium.from_recipe(
            str(path), llm=ScriptedLLM(["said"]), io="headless", session=saved
        )
        async with engine:
            assert (await engine["a"].run("hi")).text == "said"
        assert "said" not in capsys.readouterr().out
        async with await Terrarium.resume(str(saved), llm=ScriptedLLM([])) as again:
            assert {c.name for c in again.list_creatures()} == {"a", "b"}
