"""Who may make the first administrator of a server, and until when."""

import threading

import pytest

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.accounts.first_admin import COMMAND
from kohakuterrarium.api.auth.accounts.users import create_user, list_users
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.gates.entrance_mark import (
    ENTRANCE_SCOPE_KEY,
    PairedDevice,
)
from kohakuterrarium.api.deps import set_service
from tests.helpers.network.one_loop_client import one_loop_client

ROUTE = "/api/auth/first-admin"
ACCOUNT = {"username": "mira", "password": "x"}
HERE = "127.0.0.1"


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    _reset_migration_state_for_tests()
    ensure_migrated()

    def make(peer=HERE, wrap=None, **auth):
        app = create_app()
        settings = {"multi_user": "required", "bcrypt_rounds": 4} | auth
        app.state.auth_config = AuthConfig(**settings)
        if wrap is not None:
            app.add_middleware(wrap)
        return one_loop_client(app, client=(peer, 5000), base_url=f"http://{HERE}:8001")

    yield make
    set_service(None)
    _reset_migration_state_for_tests()


def _arrives_with(**marks):
    """A middleware that puts ``marks`` on the scope of every request."""

    class Marked:
        def __init__(self, app):
            self._app = app

        async def __call__(self, scope, receive, send):
            await self._app({**scope, **marks}, receive, send)

    return Marked


@pytest.mark.parametrize(
    "peer, headers, settings, may",
    [
        (HERE, {}, {}, True),
        (HERE, {"Origin": f"http://{HERE}:8001"}, {}, True),
        (HERE, {"Origin": "https://strange.example"}, {}, False),
        (HERE, {"Origin": "null"}, {}, False),
        # A strange name that leads to this computer.
        (HERE, {"Host": "strange.example:8001"}, {}, False),
        # What a proxy or a tunnel on this computer passes on.
        (HERE, {"X-Forwarded-For": "203.0.113.5"}, {}, False),
        (HERE, {"Via": "1.1 proxy"}, {}, False),
        (HERE, {"CF-Connecting-IP": "203.0.113.5"}, {}, False),
        (HERE, {"Host": "blue-cat-1.trycloudflare.com"}, {}, False),
        ("192.168.1.9", {}, {}, False),
        ("192.168.1.9", {"X-Admin-Token": "a"}, {}, False),
        ("192.168.1.9", {"X-Admin-Token": "a"}, {"admin_token": "a"}, True),
        ("192.168.1.9", {"X-Admin-Token": "b"}, {"admin_token": "a"}, False),
        ("192.168.1.9", {"X-KT-Host-Token": "h"}, {"host_token": "h"}, True),
    ],
)
def test_only_at_the_computer_or_with_a_token(server, peer, headers, settings, may):
    with server(peer, **settings) as client:
        said = client.get("/api/auth/host", headers=headers).json()
        assert said["first_admin"] == ("make" if may else "ask")
        answer = client.post(ROUTE, json=ACCOUNT, headers=headers)
        assert answer.status_code == (200 if may else 403), answer.text
        if not may:
            assert COMMAND in answer.text
    with connection() as conn:
        assert [user.role for user in list_users(conn)] == ["admin"] * may


@pytest.mark.parametrize(
    "marks",
    [
        {ENTRANCE_SCOPE_KEY: PairedDevice("d1", "Phone")},
        # No browser speaks it, but nginx does, with nothing else to tell it by.
        {"http_version": "1.0"},
    ],
    ids=["paired device", "plain nginx"],
)
def test_what_arrives_from_here_for_somebody_else(server, marks):
    with server(wrap=_arrives_with(**marks)) as client:
        assert client.post(ROUTE, json=ACCOUNT).status_code == 403


@pytest.mark.parametrize("own", [True, False], ids=["own folder", "usual folder"])
def test_the_command_finds_the_folder_of_the_server(server, monkeypatch, tmp_path, own):
    """The console says the whole line; who has no login hears of the option only."""
    if not own:
        for name in ("HOME", "USERPROFILE"):
            monkeypatch.setenv(name, str(tmp_path))
        monkeypatch.delenv("KT_CONFIG_DIR")
    with server("192.0.2.7") as client:
        told = client.app.state.missing_admin.command()
        assert told == COMMAND + (f" --home-dir {tmp_path}" if own else "")
        refused = client.post(ROUTE, json=ACCOUNT)
        assert refused.status_code == 403
        able = client.get("/api/auth/capabilities")
        asked = client.get("/api/setup")
        assert able.json()["auth"].get("own_home", False) is own
        for answer in (refused, asked):
            assert (
                COMMAND in answer.text and ("--home-dir FOLDER" in answer.text) is own
            )
        for answer in (refused, able, asked):
            assert tmp_path.name not in answer.text


def test_it_is_gone_once_there_is_one(server):
    """Two forms sent at the same moment make one administrator."""
    with connection() as conn:
        create_user(conn, "bob", "x", bcrypt_rounds=4)
    answers = []
    with server() as client:
        both = [
            threading.Thread(
                target=lambda name=name: answers.append(
                    client.post(ROUTE, json={**ACCOUNT, "username": name}).status_code
                )
            )
            for name in ("ann", "mira")
        ]
        for one in both:
            one.start()
        for one in both:
            one.join(30)
        assert sorted(answers) == [200, 404]
        assert client.post(ROUTE, json=ACCOUNT).status_code == 404
        assert "first_admin" not in client.get("/api/auth/host").json()
    with server(multi_user="off") as client:
        assert client.post(ROUTE, json=ACCOUNT).status_code == 404
