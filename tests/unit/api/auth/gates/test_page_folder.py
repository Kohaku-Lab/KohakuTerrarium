"""The key of a page's folder: it reads that folder for whoever asked for it, no more.

Faults it catches: a frame without a login gets past a gate that its maker does not pass
any more, or reads another folder, another route, or as another device.
"""

import json
import os
from collections.abc import Callable
from dataclasses import dataclass, field, replace

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.gates.launch_token import LAUNCH_ENV, QUERY_PARAM
from tests.helpers.network.entrance import Entrance

HERE = "http://127.0.0.1:8001"
ACCOUNT = {"username": "ada", "password": "ada-pass-1"}
# What the frame of a page sends: no login, and no address of its own.
FRAME = {"Origin": "null", "Cookie": "of=nobody", "Sec-Fetch-Site": "cross-site"}


@dataclass
class Maker:
    """Somebody who is let in; ``leaves`` takes that away."""

    client: TestClient
    leaves: Callable[[], object]
    headers: dict[str, str] = field(default_factory=dict)


def _with_token(tmp_path, monkeypatch) -> Maker:
    app = create_app()
    app.state.auth_config = AuthConfig(host_token="HOST", loopback_bypass=False)

    def leaves():
        app.state.auth_config = replace(app.state.auth_config, host_token="NEW")

    return Maker(TestClient(app), leaves, {"X-KT-Host-Token": "HOST"})


def _with_account(tmp_path, monkeypatch) -> Maker:
    app = create_app()
    app.state.auth_config = AuthConfig(multi_user="required", bcrypt_rounds=4)
    with connection() as conn:
        create_user(conn, "ada", ACCOUNT["password"], role="admin", bcrypt_rounds=4)
    client = TestClient(app)
    assert client.post("/api/auth/login", json=ACCOUNT).is_success
    login = "; ".join(f"{name}={value}" for name, value in client.cookies.items())
    client.cookies.clear()
    headers = {"Cookie": login}
    return Maker(
        client, lambda: client.post("/api/auth/logout", headers=headers), headers
    )


def _with_window(tmp_path, monkeypatch) -> Maker:
    monkeypatch.setenv(LAUNCH_ENV, "launch-secret")
    app = create_app()
    client = TestClient(app, base_url=HERE, follow_redirects=False)
    given = client.get(f"/?{QUERY_PARAM}=launch-secret").headers["set-cookie"]
    client.cookies.clear()
    headers = {"Cookie": given.partition(";")[0]}
    return Maker(client, app.state.launch_gate.shut, headers)


def _with_phone(tmp_path, monkeypatch) -> Maker:
    entrance = Entrance(create_app(), tmp_path)
    headers = entrance.pair()
    [device] = entrance.devices.ids()
    return Maker(entrance.client(), lambda: entrance.devices.remove(device), headers)


@pytest.fixture(params=[_with_token, _with_account, _with_window, _with_phone])
def maker(request, tmp_path, monkeypatch):
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    _reset_migration_state_for_tests()
    ensure_migrated()
    made = request.param(tmp_path, monkeypatch)
    with made.client:
        yield made
    _reset_migration_state_for_tests()


def test_a_key_reads_one_folder_as_long_as_its_maker_may(maker, tmp_path):
    site = tmp_path / "site"
    (site / "css").mkdir(parents=True)
    (site / "css" / "a b.css").write_text("h1 {}", encoding="utf-8")
    (site / "two.html").write_text("<p>two</p>", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("SECRET", encoding="utf-8")
    try:
        os.symlink(tmp_path / "secret.txt", site / "way-out.txt")
    except OSError:
        pass  # Windows asks for a right of its own.
    client = maker.client
    folder = {"folder": f"{site}/"}

    assert client.post("/api/files/page-folder", json=folder).status_code in (401, 403)
    given = client.post("/api/files/page-folder", json=folder, headers=maker.headers)
    key = given.json()["key"]

    def frame(name, method="GET", **more):
        return client.request(
            method, f"/api/files/beside/{key}/{name}", headers={**FRAME, **more}
        )

    found = frame("css/a%20b.css", Range="bytes=0-1")
    assert (found.status_code, found.text) == (206, "h1")
    assert found.headers["access-control-allow-origin"] == "*"
    assert found.headers["content-type"].startswith("text/css")
    assert "set-cookie" not in found.headers

    # Nothing but reading, and nothing but this folder.
    for name in ("..%2Fsecret.txt", "css/..%2F..%2Fsecret.txt", "..%5Csecret.txt"):
        assert frame(name).status_code in (401, 404), name
    whole = str(tmp_path / "secret.txt").replace("\\", "/")
    for name in ("way-out.txt", "/" + whole.lstrip("/"), whole, "~/secret.txt"):
        answer = frame(name)
        assert answer.status_code >= 400 and "SECRET" not in answer.text, name
    for method in ("POST", "PUT", "DELETE"):
        assert frame("css/a%20b.css", method).status_code >= 400
    raw = f"/api/files/raw?path={whole}"
    for path in (raw, f"/api/files/page-folder/{key}", "/api/sessions/active"):
        assert client.get(path, headers=FRAME).status_code in (401, 403), path
    other = client.get(f"/api/files/beside/{'x' * 43}/two.html", headers=FRAME)
    assert other.status_code in (401, 403, 404)

    # What was missing is known to its maker, by name and reason.
    frame("gone.mp3")
    missed = client.get(f"/api/files/page-folder/{key}", headers=maker.headers).json()
    assert {"name": "gone.mp3", "code": "missing"} in missed["missed"]

    # What its maker names elsewhere it reads too, that file and no other.
    more = f"/api/files/page-folder/{key}"
    asked = {"paths": [whole]}
    assert client.post(more, json=asked, headers=FRAME).status_code in (401, 403)
    [name] = client.post(more, json=asked, headers=maker.headers).json()["names"]
    assert frame(name).text == "SECRET"
    for other in (f"{name}/x", f"~{'0' * 12}/secret.txt"):
        assert frame(other).status_code >= 400, other

    # It ends with the last page that uses it.
    client.post(more, json={"views": 1}, headers=maker.headers)
    end = f"/api/files/beside/{key}/"
    client.post(end, headers=maker.headers)
    assert frame("two.html").status_code == 200
    client.post(end, headers=maker.headers)
    assert frame("two.html").status_code in (401, 403, 404)
    given = client.post("/api/files/page-folder", json=folder, headers=maker.headers)
    key = given.json()["key"]

    # A frame that leaves for another page shows no file: it has KT open it.
    left = frame("two.html", **{"Sec-Fetch-Dest": "iframe"})
    assert json.dumps("two.html") in left.text and "<p>two" not in left.text

    maker.leaves()
    assert frame("css/a%20b.css").status_code in (401, 403, 404)


def test_a_key_of_a_phone_is_good_at_its_entrance_only(tmp_path):
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    app = create_app()
    entrance = Entrance(app, tmp_path)
    paired = entrance.pair()
    with entrance.client() as phone, TestClient(app) as computer:
        asked = {"folder": f"{tmp_path}/"}
        given = phone.post("/api/files/page-folder", json=asked, headers=paired)
        path = f"/api/files/beside/{given.json()['key']}/a.txt"
        assert phone.get(path, headers=FRAME).text == "a"
        assert computer.get(path, headers=FRAME).status_code == 404
        # And one of the computer is none of a phone.
        given = computer.post("/api/files/page-folder", json=asked)
        path = f"/api/files/beside/{given.json()['key']}/a.txt"
        assert computer.get(path, headers=FRAME).text == "a"
        assert phone.get(path, headers=FRAME).status_code == 401
