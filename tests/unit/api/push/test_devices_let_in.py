"""A device whose page would not get in any more is sent nothing.

Each row ends what let the device in; what stays good beside it is asserted too.
"""

import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.accounts.sessions import delete_session
from kohakuterrarium.api.auth.accounts.tokens import create_token, delete_token
from kohakuterrarium.api.auth.accounts.users import create_user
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
from kohakuterrarium.api.auth.logins import begin_login

from tests.helpers.network.local_server import serving
from tests.helpers.network.push_service import PushService, Subscription

WORDS = {"testTitle": "It works", "testBody": "Like this."}


def switched_on(client: TestClient, name: str, **request) -> str:
    """The id of a browser that was switched on."""
    one = Subscription(name)
    key = client.get("/api/push", **request).json()["key"]
    body = {"endpoint": one.endpoint, "keys": one.keys, "key": key, "words": WORDS}
    answer = client.put("/api/push/devices", json=body, **request)
    assert answer.status_code == 200, answer.text
    return answer.json()["id"]


@pytest.fixture
def service(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    _reset_migration_state_for_tests()
    app = PushService()
    with serving(app) as url:

        async def led(endpoint: str) -> dict:
            path = endpoint.removeprefix("https://push.example")
            return {"url": url + path, "headers": {}, "extensions": {}}

        monkeypatch.setattr("kohakuterrarium.api.push.sender.pinned", led)
        yield app
    _reset_migration_state_for_tests()


def test_a_login_or_token_that_ended_takes_its_device_along(service):
    app = create_app()
    app.state.auth_config = AuthConfig(multi_user="required", bcrypt_rounds=4)
    ensure_migrated()
    with connection() as db:
        ann = create_user(db, "ann", "x", bcrypt_rounds=4)
        bob = create_user(db, "bob", "x", bcrypt_rounds=4)
        login = begin_login(db, ann.id, expire_hours=1)[0].session_id
        token, row = create_token(db, ann.id, "phone")
        other = begin_login(db, bob.id, expire_hours=1)[0].session_id
    client = TestClient(app)
    by_login = {"headers": {"Cookie": f"kt_session={login}"}}
    by_token = {"headers": {"Authorization": f"Bearer {token}"}}
    by_bob = {"headers": {"Cookie": f"kt_session={other}"}}
    assert client.get("/api/push").status_code == 401

    first = switched_on(client, "login", **by_login)
    second = switched_on(client, "token", **by_token)
    third = switched_on(client, "bob", **by_bob)

    def known(**request) -> set[str]:
        rows = client.get("/api/push", **request).json()["devices"]
        return {device["id"] for device in rows}

    # Each account sees and touches its own only.
    assert known(**by_login) == {first, second} and known(**by_bob) == {third}
    assert client.delete(f"/api/push/devices/{first}", **by_bob).status_code == 404
    tried = client.post(f"/api/push/devices/{first}/try", **by_login).json()
    assert tried == {"sent": True, "trouble": ""}
    assert service.next().path == "/login"

    with connection() as db:
        delete_session(db, login)
    gone = client.post(f"/api/push/devices/{first}/try", **by_token).json()
    assert gone["sent"] is False and service.none_came()
    assert known(**by_token) == {second}
    with connection() as db:
        delete_token(db, ann.id, row.id)
        login = begin_login(db, ann.id, expire_hours=1)[0].session_id
    assert known(headers={"Cookie": f"kt_session={login}"}) == set()
    assert known(**by_bob) == {third}


def test_a_paired_device_that_was_removed_and_another_host_token(service):
    app = create_app()
    phone, _ = app.state.remote_access.devices.add("Phone", "home")

    async def from_the_phone(scope, receive, send):
        if (
            scope["type"] == "http"
            and dict(scope["headers"]).get(b"x-from") == b"phone"
        ):
            scope[ENTRANCE_SCOPE_KEY] = PairedDevice(id=phone.id, name="Phone")
        await app(scope, receive, send)

    client = TestClient(from_the_phone)
    paired = switched_on(client, "phone", headers={"X-From": "phone"})
    here = switched_on(client, "here")

    def known() -> set[str]:
        return {device["id"] for device in client.get("/api/push").json()["devices"]}

    assert known() == {paired, here}
    app.state.remote_access.devices.remove(phone.id)
    assert known() == {here}
    app.state.auth_config = AuthConfig(host_token="new")
    assert asyncio.run(app.state.push.devices_of(None)) == []


def test_a_server_with_another_host_token_leaves_the_devices_of_the_first(
    service, monkeypatch
):
    let_in, other = create_app(), create_app()
    other.state.auth_config = AuthConfig(host_token="another")
    monkeypatch.setattr("kohakuterrarium.session.run_state.SERVER_KEY", "port:1")
    one = switched_on(TestClient(let_in), "one")
    monkeypatch.setattr("kohakuterrarium.session.run_state.SERVER_KEY", "port:2")
    assert asyncio.run(other.state.push.devices_of(None)) == []
    assert [d.id for d in asyncio.run(let_in.state.push.devices_of(None))] == [one]


def test_dead_subscriptions_and_other_keys_are_dropped(service):
    client = TestClient(create_app())
    one = switched_on(client, "one")

    def tried() -> dict:
        return client.post(f"/api/push/devices/{one}/try").json()

    # The service is not well: the device stays, and its trouble is told.
    service.answers = [503, 403]
    for status in ("503", "403"):
        assert status in tried()["trouble"]
        (row,) = client.get("/api/push").json()["devices"]
        assert status in row["trouble"]
    assert tried() == {"sent": True, "trouble": ""}
    assert client.get("/api/push").json()["devices"][0]["trouble"] == ""
    # The browser ended the subscription.
    service.answers = [410]
    assert tried()["sent"] is False
    assert client.get("/api/push").json()["devices"] == []

    two = Subscription("two")
    given = {"endpoint": two.endpoint, "keys": two.keys, "key": "another"}
    assert client.put("/api/push/devices", json=given).status_code == 409
    for endpoint in ("http://push.example/x", "https:/x", "file:///x"):
        answer = client.put("/api/push/devices", json={**given, "endpoint": endpoint})
        assert answer.status_code == 422


def test_a_browser_that_got_another_subscription_is_the_same_device(service):
    client = TestClient(create_app())

    def renew(name: str, was: str) -> httpx.Response:
        one = Subscription(name)
        key = client.get("/api/push").json()["key"]
        body = {"endpoint": one.endpoint, "keys": one.keys, "key": key, "was": was}
        return client.put("/api/push/devices", json=body)

    first = switched_on(client, "a")
    (before,) = client.get("/api/push").json()["devices"]
    second = renew("b", first).json()["id"]
    (after,) = client.get("/api/push").json()["devices"]
    assert (after["id"], after["since"]) == (second, before["since"])
    # Its user switched it off meanwhile: the browser alone does not switch it on again.
    client.delete(f"/api/push/devices/{second}")
    assert renew("c", second).status_code == 410
    assert client.get("/api/push").json()["devices"] == []
