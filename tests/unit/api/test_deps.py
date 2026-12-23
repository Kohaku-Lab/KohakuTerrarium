"""Unit tests for :mod:`kohakuterrarium.api.deps`."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.api.auth.scopes import Scopes
from kohakuterrarium.api.deps import (
    _session_dir,
    get_service_legacy as get_service,
    has_accounts,
    node_of,
    set_service,
    shared_node,
    stop_shared,
)


@pytest.fixture(autouse=True)
def _reset_singleton():
    set_service(None)
    yield
    set_service(None)


# ── _session_dir ─────────────────────────────────────────────────


class TestSessionDir:
    def test_default(self, monkeypatch):
        # ``_session_dir`` now derives from ``config_dir() / sessions``
        # when ``KT_SESSION_DIR`` is unset.  Verify the HOME-derived
        # fallback by clearing BOTH env vars (the autouse fixture in
        # conftest.py sets ``KT_CONFIG_DIR`` to tmp).
        monkeypatch.delenv("KT_SESSION_DIR", raising=False)
        monkeypatch.delenv("KT_CONFIG_DIR", raising=False)
        assert _session_dir() == str(Path.home() / ".kohakuterrarium" / "sessions")

    def test_env_override(self, monkeypatch):
        monkeypatch.setenv("KT_SESSION_DIR", "/custom/path")
        assert _session_dir() == "/custom/path"

    def test_file_uri_env_override(self, tmp_path, monkeypatch):
        target = (tmp_path / "sessions").resolve()
        monkeypatch.setenv("KT_SESSION_DIR", target.as_uri())
        assert _session_dir() == str(target)

    def test_kt_config_dir_overrides_default_subdir(self, tmp_path, monkeypatch):
        # When KT_SESSION_DIR is unset, KT_CONFIG_DIR drives the fallback
        # — pollution-safe by construction.
        monkeypatch.delenv("KT_SESSION_DIR", raising=False)
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "custom-config"))
        assert _session_dir() == str(tmp_path / "custom-config" / "sessions")


# ── set_service / get_service ────────────────────────────────────


class _FakeService:
    def __init__(self):
        self.meta_lookup_set = False

    def set_runtime_graph_meta_lookup(self, fn):
        self.meta_lookup_set = True


class TestServiceSingleton:
    def test_set_and_get_service(self):
        svc = _FakeService()
        set_service(svc)
        assert get_service() is svc

    def test_set_none_clears(self):
        svc = _FakeService()
        set_service(svc)
        set_service(None)
        # get_service will now lazy-instantiate a real LocalTerrariumService,
        # which we don't want to actually do — install another fake first.
        svc2 = _FakeService()
        set_service(svc2)
        assert get_service() is svc2

    def test_the_first_call_makes_a_node_and_later_ones_use_it(self, tmp_path):
        service = get_service()
        assert get_service() is service is shared_node().service
        assert service.connected_nodes() == ()
        assert shared_node().session_dir == Path(_session_dir())
        assert not (shared_node().session_dir / "mirror").exists()

    async def test_the_node_stops_and_the_next_call_makes_another(self):
        node = shared_node()
        await stop_shared()
        with pytest.raises(RuntimeError, match="stopped"):
            await node.open()
        assert shared_node() is not node
        await stop_shared()

    async def test_a_given_service_stops_with_its_engine(self):
        stopped = []

        async def shutdown():
            stopped.append(True)

        set_service(SimpleNamespace(engine=SimpleNamespace(shutdown=shutdown)))
        await stop_shared()
        assert stopped == [True]


# ── one node per account ─────────────────────────────────────────


def test_without_accounts_everybody_gets_the_shared_node():
    state = SimpleNamespace(scopes=Scopes(), auth_config=AuthConfig())
    assert not has_accounts(state)
    assert node_of(state, None) is shared_node()
    assert state.scopes.live_user_ids() == []


async def test_with_accounts_nobody_gets_the_shared_node():
    state = SimpleNamespace(
        scopes=Scopes(), auth_config=AuthConfig(multi_user="optional")
    )
    assert has_accounts(state)
    ann, ben = (
        User(
            id=number,
            username=name,
            role="user",
            is_active=True,
            created_at="",
            last_login_at=None,
        )
        for number, name in ((1, "ann"), (2, "ben"))
    )
    nodes = [node_of(state, who) for who in (ann, ben, None)]
    assert len({id(node) for node in (*nodes, shared_node())}) == 4
    assert len({node.session_dir for node in nodes}) == 3
    assert node_of(state, ann) is nodes[0]
    await state.scopes.evict_all_async()
