"""Whose node a request reaches, and where sessions are kept."""

import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.nodes.scopes import Scopes
from kohakuterrarium.api.deps import (
    _session_dir,
    has_accounts,
    node_of,
    set_service,
    shared_node,
    stop_shared,
)


@pytest.fixture(autouse=True)
def _own_node():
    set_service(None)
    yield
    set_service(None)


@pytest.mark.parametrize("given", ["nothing", "config", "sessions", "sessions as url"])
def test_the_folder_of_the_sessions(tmp_path, monkeypatch, given):
    for name in ("KT_SESSION_DIR", "KT_CONFIG_DIR"):
        monkeypatch.delenv(name, raising=False)
    wanted = Path.home() / ".kohakuterrarium" / "sessions"
    if given == "config":
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "kt"))
        wanted = tmp_path / "kt" / "sessions"
    elif given.startswith("sessions"):
        wanted = (tmp_path / "saved").resolve()
        url = given.endswith("url")
        monkeypatch.setenv("KT_SESSION_DIR", wanted.as_uri() if url else str(wanted))
    assert Path(_session_dir()) == wanted


async def test_requests_that_come_together_get_one_node():
    """A second node would hold the sessions open that nobody reaches through it."""
    together = threading.Barrier(8)

    def ask(_):
        together.wait()
        return shared_node()

    with ThreadPoolExecutor(8) as threads:
        nodes = [*threads.map(ask, range(8))]
    assert len({id(node) for node in nodes}) == 1
    await stop_shared()
    assert shared_node() is not nodes[0], "one that stopped is not used again"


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
