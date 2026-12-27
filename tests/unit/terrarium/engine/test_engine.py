"""Unit tests for :mod:`kohakuterrarium.terrarium.engine.engine`.

We exercise the Terrarium engine using ``TestTerrariumBuilder`` to
populate it with ``_FakeAgent``-backed creatures. No real LLM or
session store is involved.
"""

from types import SimpleNamespace

import pytest

from kohakuterrarium.errors import SessionNotResumableError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.drive.store.store import (
    DriveRepositoryClosedError,
)
from kohakuterrarium.terrarium.graph.identity import GraphNameConflictError
from kohakuterrarium.terrarium.session import autosession
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.terrarium import _FakeAgent, TestTerrariumBuilder

# ── add_creature / remove_creature ─────────────────────────────


class TestAddRemoveCreature:

    @pytest.mark.parametrize("where", ["its session", "its tools", "its start"])
    async def test_a_creature_that_cannot_be_added_leaves_nothing(
        self, monkeypatch, where
    ):
        t = Terrarium()
        creature = Creature(
            creature_id="alice", name="alice", agent=_FakeAgent("alice")
        )

        async def fail(*args, **kwargs):
            raise RuntimeError("cannot finish")

        def fail_now(*args, **kwargs):
            raise RuntimeError("cannot finish")

        match where:
            case "its session":
                monkeypatch.setattr(autosession, "attach_for_new_creature", fail)
            case "its tools":
                monkeypatch.setattr(t._drive_runtime, "attach_creature", fail_now)
            case "its start":
                creature.agent.start = fail
        try:
            with pytest.raises(RuntimeError, match="cannot finish"):
                await t.add_creature(creature)
            assert t.list_creatures() == []
            assert t.list_graphs() == []
        finally:
            await t.shutdown()

    @pytest.mark.parametrize("by", ["its name", "its config"])
    @pytest.mark.parametrize("persisted", [False, True])
    async def test_a_second_one_of_a_name_is_refused_before_it_joins(
        self, by, persisted
    ):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        graph_id = t.get_creature("alice").graph_id
        name = "alice" if by == "its name" else "other"
        second = Creature(creature_id="second", name=name, agent=_FakeAgent(name))
        if by == "its config":
            second.config = SimpleNamespace(name="alice")
        if persisted:
            t._session_stores[graph_id] = object()
        try:
            with pytest.raises(
                (SessionNotResumableError, ValueError), match="already contains"
            ):
                await t.add_creature(second, graph=graph_id, start=False)
            assert t.get_graph(graph_id).creature_ids == {"alice"}
        finally:
            t._session_stores.clear()
            await t.shutdown()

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


# ── subscribe ──────────────────────────────────────────────────


class TestSubscribe:

    @pytest.mark.parametrize(
        "given", [{"llm": "a/b"}, {"fallback_llm": "a/b"}, {"tools": [object()]}]
    )
    async def test_what_a_built_creature_cannot_take_any_more_is_refused(self, given):
        async with Terrarium() as t:
            made = Creature(creature_id="pre", name="pre", agent=_FakeAgent(name="pre"))
            with pytest.raises(ValueError, match=next(iter(given))):
                await t.add_creature(made, **given)
            assert "pre" not in t


# ── add_creature(tools=, plugins=) threading ────────────────────


class TestAttachSessionReplace:
    """Re-attaching a store to a graph closes the previous one, releasing
    its native handles + writer lock (otherwise an autosession-minted,
    writer-locked store leaks its lock and blocks later resume)."""

    async def test_replacing_store_closes_previous_and_frees_lock(self, tmp_path):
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


class TestFromRecipe:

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
