"""What lets somebody in is long enough not to be guessed, and new each time."""

import pytest

from kohakuterrarium.api.auth import logins
from kohakuterrarium.api.auth.accounts import invitations
from kohakuterrarium.api.auth.accounts import tokens
from kohakuterrarium.api.auth.accounts import users
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.gates.socket_ticket import SocketTickets
from kohakuterrarium.api.link.keys import LinkKeys
from kohakuterrarium.api.remote_access.agents.store import AgentStore
from kohakuterrarium.api.remote_access.pages.desk import PageDesk
from kohakuterrarium.api.remote_access.pairing.desk import PairingDesk
from kohakuterrarium.api.remote_access.pairing.devices import DeviceStore
from kohakuterrarium.laboratory.host_token import (
    host_token_path,
    load_or_make_host_token,
)


def _nobody():
    """Hears that a desk shows something else."""


def _agent_tokens(folder):
    store = AgentStore(folder / "agents.json")
    client = {"client_id": "c1", "redirect_uris": ["https://b.example/back"]}
    return store.add("Claude", "https://a.example", client=client, host="b.example")[1]


def _device(folder):
    cookie = DeviceStore(folder / "devices.json").add("iPhone", "home")[1]
    return cookie.partition(".")[2]


def _machines(_folder):
    host_token_path().unlink(missing_ok=True)
    return load_or_make_host_token()


def _ticket(_folder):
    return SocketTickets().issue("/ws/x", None, admin_token=False)


OF_ACCOUNTS = {
    "token": (64, lambda conn, user: tokens.create_token(conn, user, "t")[0]),
    "invitation": (64, lambda conn, user: invitations.create(conn, created_by=user)[0]),
    "login": (
        43,
        lambda c, user: logins.begin_login(c, user, expire_hours=1)[0].session_id,
    ),
}
OF_THE_SERVER = {
    "machines": (32, _machines),
    "socket ticket": (43, _ticket),
    "paired device": (43, _device),
    "code for a device": (8, lambda _: PairingDesk(_nobody).new_code()),
    "code for a page": (8, lambda _: PageDesk(_nobody).new_code()),
    "code for an outside agent": (
        19,
        lambda folder: LinkKeys(folder / "link.db").invite(privileged=False)[0],
    ),
    "key of an agent": (
        43,
        lambda folder: AgentStore(folder / "agents.json").add_key("a", "b").key,
    ),
    "access of an agent": (43, lambda folder: _agent_tokens(folder).access),
    "renewal of an agent": (43, lambda folder: _agent_tokens(folder).refresh),
}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    _reset_migration_state_for_tests()
    yield tmp_path
    _reset_migration_state_for_tests()


@pytest.mark.parametrize("kind", OF_ACCOUNTS)
def test_of_an_account(folder, kind):
    length, make = OF_ACCOUNTS[kind]
    ensure_migrated()
    with connection() as conn:
        user = users.create_user(conn, "ann", "x", bcrypt_rounds=4).id
        first, second = make(conn, user), make(conn, user)
    assert first != second and min(len(first), len(second)) >= length


@pytest.mark.parametrize("kind", OF_THE_SERVER)
def test_of_the_server(folder, kind):
    length, make = OF_THE_SERVER[kind]
    first, second = make(folder), make(folder)
    assert first != second and min(len(first), len(second)) >= length
