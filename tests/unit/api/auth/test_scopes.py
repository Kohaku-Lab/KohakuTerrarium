"""Unit tests for :class:`Scopes`, with real nodes and engines."""

import asyncio
from functools import partial
from pathlib import Path

import pytest

import kohakuterrarium.bootstrap.agent_init as agent_init
import kohakuterrarium.bootstrap.llm as bootstrap_llm
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.scopes import (
    Scopes,
    _user_session_dir,
    user_is_admin,
)
from kohakuterrarium.api.auth.users import create_user
from kohakuterrarium.laboratory._internal.door import Door
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.terrarium import host_resources_allowed
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.terrarium import _FakeAgent
from kohakuterrarium.utils.file.scope import FolderScope
from kohakuterrarium.utils.limits import Limits
from tests.helpers.lab_sockets import join


@pytest.fixture
def fresh_dirs(tmp_path, monkeypatch):
    """Redirect KT_CONFIG_DIR so per-user session dirs land in tmp."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    yield tmp_path


class TestSessionDirResolution:
    def test_none_user_uses_shared_sessions(self, fresh_dirs):
        path = _user_session_dir(None)
        assert path == fresh_dirs / "sessions"

    def test_user_id_under_users_namespace(self, fresh_dirs):
        path = _user_session_dir(42)
        assert path == fresh_dirs / "users" / "42" / "sessions"

    def test_session_dir_is_created_on_first_access(self, fresh_dirs):
        scopes = Scopes(max_active=2)
        scopes.get_or_create(7)
        assert (fresh_dirs / "users" / "7" / "sessions").is_dir()
        asyncio.run(scopes.evict_all_async())


class TestGetOrCreate:
    def test_an_account_works_in_its_own_folders(self, fresh_dirs):
        scopes = Scopes(max_active=1)
        node = scopes.get_or_create(7)
        assert node.session_dir == fresh_dirs / "users" / "7" / "sessions"
        assert Path(node.engine._session_dir) == node.session_dir
        assert Path(node.engine.data_dir) == fresh_dirs / "users" / "7"
        assert node.engine.host_resources is False and node.engine.limits is None
        asyncio.run(scopes.evict_all_async())

    async def test_what_its_creatures_know_of_the_group_is_kept_up_to_date(
        self, fresh_dirs
    ):
        scopes = Scopes()
        scopes.loop = asyncio.get_running_loop()
        node = await asyncio.to_thread(scopes.get_or_create, 7)
        # The node was made in another thread and starts on this loop.
        async with asyncio.timeout(5):
            while node.engine._runtime_prompt._task is None:
                await asyncio.sleep(0.01)
        await scopes.evict_all_async()

    def test_same_user_returns_same_engine(self, fresh_dirs):
        scopes = Scopes(max_active=4)
        e1 = scopes.get_or_create(1).engine
        e2 = scopes.get_or_create(1).engine
        assert e1 is e2
        asyncio.run(scopes.evict_all_async())

    def test_different_users_get_different_engines(self, fresh_dirs):
        scopes = Scopes(max_active=4)
        e1 = scopes.get_or_create(1).engine
        e2 = scopes.get_or_create(2).engine
        assert e1 is not e2
        asyncio.run(scopes.evict_all_async())

    def test_anonymous_slot_is_shared(self, fresh_dirs):
        scopes = Scopes(max_active=4)
        e1 = scopes.get_or_create(None).engine
        e2 = scopes.get_or_create(None).engine
        assert e1 is e2
        asyncio.run(scopes.evict_all_async())

    def test_anonymous_and_user_are_distinct(self, fresh_dirs):
        scopes = Scopes(max_active=4)
        anon = scopes.get_or_create(None).engine
        named = scopes.get_or_create(1).engine
        assert anon is not named
        asyncio.run(scopes.evict_all_async())


class TestHostResources:
    def test_only_admin_engines_get_host_resources(self, fresh_dirs):
        scopes = Scopes(max_active=4)
        assert scopes.get_or_create(1, is_admin=True).engine.host_resources is True
        assert scopes.get_or_create(2, is_admin=False).engine.host_resources is False
        assert scopes.get_or_create(None, is_admin=True).engine.host_resources is False
        asyncio.run(scopes.evict_all_async())

    def test_role_change_updates_the_live_engine(self, fresh_dirs):
        scopes = Scopes(max_active=4)
        engine = scopes.get_or_create(1, is_admin=True).engine
        assert scopes.get_or_create(1, is_admin=False).engine is engine
        assert engine.host_resources is False
        scopes.get_or_create(1, is_admin=True)
        assert engine.host_resources is True
        asyncio.run(scopes.evict_all_async())

    async def test_an_account_that_becomes_limited_starts_afresh(self, fresh_dirs):
        scopes = Scopes(max_active=4)
        scopes.loop = asyncio.get_running_loop()
        engine = scopes.get_or_create(1, limited=False).engine
        agent = _FakeAgent("shell")
        await engine.add_creature(
            Creature(creature_id="shell", name="shell", agent=agent)
        )
        assert engine.limits is None and agent.is_running

        limited = scopes.get_or_create(1, limited=True).engine
        assert limited is not engine and limited.limits is not None
        assert limited.list_creatures() == []
        async with asyncio.timeout(10):
            while agent.is_running:
                await asyncio.sleep(0.01)

        assert scopes.get_or_create(1, limited=False).engine is limited
        assert limited.limits is None
        await scopes.evict_all_async()

    def test_named_folders_reach_the_creatures_that_run(self, fresh_dirs):
        named = [fresh_dirs / "a"]
        for name in "ab":
            (fresh_dirs / name).mkdir()
        scopes = Scopes(
            limits_resolver=lambda _user: Limits(partial(FolderScope, list(named)))
        )
        limits = scopes.get_or_create(1, limited=True).engine.limits
        assert not limits.refusal(fresh_dirs / "a") and limits.refusal(fresh_dirs / "b")
        named[:] = [fresh_dirs / "b"]
        assert scopes.get_or_create(1, limited=True).engine.limits is limits
        assert limits.refusal(fresh_dirs / "a") and not limits.refusal(fresh_dirs / "b")
        asyncio.run(scopes.evict_all_async())

    def test_a_failed_lookup_stops_nothing_that_runs(self, fresh_dirs):
        scopes = Scopes(limited_resolver=lambda _user: True)
        engine = scopes.get_or_create(1, limited=False).engine
        assert scopes.get_or_create(1).engine is engine
        assert scopes.get_or_create(2).engine.limits is not None
        asyncio.run(scopes.evict_all_async())

    def test_resolver_decides_when_the_caller_does_not(self, fresh_dirs):
        asked = []

        def resolver(user_id):
            asked.append(user_id)
            return user_id == 1

        scopes = Scopes(max_active=4, admin_resolver=resolver)
        assert scopes.get_or_create(1).engine.host_resources is True
        assert scopes.get_or_create(2).engine.host_resources is False
        assert scopes.get_or_create(1, is_admin=False).engine.host_resources is False
        assert asked == [1, 2]
        assert scopes.peek(1).engine.host_resources is False
        assert scopes.peek(99) is None
        asyncio.run(scopes.evict_all_async())

    async def test_feed_triggers_see_their_engine_role(self, fresh_dirs, monkeypatch):
        def scripted(config, llm=None):
            return ScriptedLLM(["ok"])

        monkeypatch.setattr(agent_init, "create_llm_provider", scripted)
        monkeypatch.setattr(bootstrap_llm, "create_llm_provider", scripted)
        creature_dir = fresh_dirs / "feed"
        creature_dir.mkdir()
        (creature_dir / "config.yaml").write_text(
            "name: feed\ninput:\n  type: none\noutput:\n  type: stdout\n"
            "triggers:\n  - type: timer\n    name: tick\n    prompt: tick\n"
            "    options:\n      interval: 3600\n",
            encoding="utf-8",
        )
        scopes = Scopes(max_active=4)
        try:
            for user_id, admin in ((1, True), (2, False)):
                engine = scopes.get_or_create(user_id, is_admin=admin).engine
                creature = await engine.add_creature(str(creature_dir))
                tick = creature.agent.trigger_manager.get_trigger("tick")
                assert host_resources_allowed(tick) is admin
        finally:
            await scopes.evict_all_async()

    def test_failing_resolver_denies(self, fresh_dirs):
        def resolver(user_id):
            raise RuntimeError("db down")

        scopes = Scopes(max_active=4, admin_resolver=resolver)
        assert scopes.get_or_create(1).engine.host_resources is False
        asyncio.run(scopes.evict_all_async())

    def test_db_resolver_reads_the_user_role(self, fresh_dirs, monkeypatch):
        monkeypatch.setenv("KT_AUTH_DB", str(fresh_dirs / "auth.db"))
        _reset_migration_state_for_tests()
        ensure_migrated()
        with connection() as conn:
            admin = create_user(conn, "root", "pw", role="admin", bcrypt_rounds=4)
            user = create_user(conn, "bob", "pw", role="user", bcrypt_rounds=4)
        assert user_is_admin(admin.id) is True
        assert user_is_admin(user.id) is False
        assert user_is_admin(None) is False
        assert user_is_admin(12345) is False
        _reset_migration_state_for_tests()


class TestLruEviction:
    def test_oldest_evicted_at_capacity(self, fresh_dirs):
        scopes = Scopes(max_active=2)
        scopes.get_or_create(1)  # oldest
        scopes.get_or_create(2)
        # Insert third user → triggers eviction of the LRU.
        scopes.get_or_create(3)
        live = set(scopes.live_user_ids())
        assert 1 not in live
        assert {2, 3}.issubset(live)
        asyncio.run(scopes.evict_all_async())

    def test_touch_keeps_user_alive(self, fresh_dirs):
        scopes = Scopes(max_active=2)
        scopes.get_or_create(1)
        scopes.get_or_create(2)
        # Touch 1 so it's no longer the LRU.
        scopes.get_or_create(1)
        scopes.get_or_create(3)  # forces eviction
        live = set(scopes.live_user_ids())
        # 2 was LRU after the touch — it should be the one evicted.
        assert 2 not in live
        assert {1, 3}.issubset(live)
        asyncio.run(scopes.evict_all_async())

    def test_touch_under_clock_tie(self, fresh_dirs):
        # Simulates the Windows ``time.monotonic()`` low-resolution
        # case: back-to-back calls in a busy loop can all return the
        # same float value (the kernel scheduler tick + float
        # precision conspire to lose ~100ns deltas).  In that case
        # LRU eviction must fall back on dict iteration order =
        # insertion / touch order, not the tied timestamps.  Audit
        # caught this when the CI matrix for Windows + py312 went
        # red on ``test_touch_keeps_user_alive`` with the wrong
        # user evicted.
        scopes = Scopes(max_active=2)
        # Pin every monotonic() read to the same value so ALL
        # touches tie.
        scopes._monotonic = lambda: 42.0  # type: ignore[assignment]
        scopes.get_or_create(1)
        scopes.get_or_create(2)
        scopes.get_or_create(1)  # touch 1 — must reorder despite tie
        scopes.get_or_create(3)
        live = set(scopes.live_user_ids())
        assert (
            2 not in live
        ), f"under clock-tie, 2 should be evicted (LRU); got live={live}"
        assert {1, 3}.issubset(live)
        asyncio.run(scopes.evict_all_async())


class TestEvict:
    def test_evict_specific_user(self, fresh_dirs):
        scopes = Scopes(max_active=4)
        scopes.get_or_create(1)
        scopes.get_or_create(2)
        assert scopes.evict(1) is True
        assert scopes.evict(1) is False  # already gone
        assert 1 not in set(scopes.live_user_ids())
        assert 2 in set(scopes.live_user_ids())
        asyncio.run(scopes.evict_all_async())

    def test_evict_anonymous(self, fresh_dirs):
        scopes = Scopes(max_active=4)
        scopes.get_or_create(None)
        assert scopes.evict(None) is True
        assert None not in set(scopes.live_user_ids())

    def test_evict_all(self, fresh_dirs):
        scopes = Scopes(max_active=4)
        scopes.get_or_create(1)
        scopes.get_or_create(2)
        scopes.get_or_create(None)
        assert asyncio.run(scopes.evict_all_async()) == 3
        assert scopes.live_user_ids() == []


class TestWorkers:
    async def test_a_node_with_a_worker_is_not_stopped_for_another(self, fresh_dirs):
        scopes = Scopes(max_active=1)
        node = scopes.get_or_create(1)
        host = await node.open()
        door = Door(WebSocketTransport(), lambda _token: asyncio.sleep(0, host))
        await door.open("127.0.0.1", 0)
        worker = await join(door, "w1")
        scopes.get_or_create(2)
        assert set(scopes.live_user_ids()) == {1, 2}
        assert node.service.connected_nodes() == ("w1",)
        assert scopes.peek(2).service.connected_nodes() == ()
        await worker.stop()
        await door.close()
        await scopes.evict_all_async()
        assert not host.is_running


async def busy_engine(scopes, user_id):
    """An engine that hosts a running creature (for example one waiting on a trigger)."""
    engine = scopes.get_or_create(user_id).engine
    creature = Creature(creature_id="worker", name="worker", agent=_FakeAgent("worker"))
    await engine.add_creature(creature)
    return engine


class TestEnginesHostingCreaturesAreNeverStopped:
    async def test_capacity_pressure_does_not_stop_a_busy_engine(self, fresh_dirs):
        scopes = Scopes(max_active=1)
        busy = await busy_engine(scopes, 1)

        scopes.get_or_create(2)
        await asyncio.sleep(0)

        assert set(scopes.live_user_ids()) == {1, 2}
        assert [c.name for c in busy.list_creatures()] == ["worker"]
        await scopes.evict_all_async()

    async def test_capacity_pressure_stops_an_idle_engine_before_a_busy_one(
        self, fresh_dirs
    ):
        scopes = Scopes(max_active=2)
        busy = await busy_engine(scopes, 1)
        scopes.get_or_create(2)

        scopes.get_or_create(3)
        await asyncio.sleep(0)

        assert set(scopes.live_user_ids()) == {1, 3}
        assert len(busy.list_creatures()) == 1
        await scopes.evict_all_async()

    async def test_engines_are_not_expired_by_the_passage_of_time(self, fresh_dirs):
        clock = [1000.0]
        scopes = Scopes(max_active=4)
        scopes._monotonic = lambda: clock[0]  # type: ignore[assignment]
        busy = await busy_engine(scopes, 1)
        idle = scopes.get_or_create(2).engine

        clock[0] += 30 * 24 * 3600
        await asyncio.sleep(0)

        assert scopes.get_or_create(1).engine is busy
        assert scopes.get_or_create(2).engine is idle
        assert len(busy.list_creatures()) == 1
        await scopes.evict_all_async()
