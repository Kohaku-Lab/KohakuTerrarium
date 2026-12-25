"""``/api/app/shims``: opt-in terminal command for desktop installs."""

import sys

import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from kohakuterrarium.api.routes.app import shims as app_shims
from kohakuterrarium.hosting.installs import shims


@pytest.fixture
def home(monkeypatch, tmp_path):
    """Per-user locations under tmp_path and a recorded PATH."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("KT_PYTHON", sys.executable)
    monkeypatch.setenv("KT_BOOTSTRAP_DIR", str(tmp_path / "bootstrap"))
    path = {"on": False, "calls": []}
    monkeypatch.setattr(app_shims, "is_on_user_path", lambda directory: path["on"])
    monkeypatch.setattr(
        app_shims,
        "add_to_user_path",
        lambda directory: path.update(on=True)
        or path["calls"].append(("add", directory)),
    )
    monkeypatch.setattr(
        app_shims,
        "remove_from_user_path",
        lambda directory: path.update(on=False)
        or path["calls"].append(("remove", directory)),
    )
    return path


def _client(address="127.0.0.1"):
    app = FastAPI()
    app.include_router(app_shims.router, prefix="/api/app")
    return TestClient(app, client=(address, 5000))


def test_source_mode_cannot_replace_or_remove_installed_commands(home):
    client = _client()
    client.app.state.desktop_source = True
    assert client.get("/api/app/shims").json()["supported"] is False
    for action in ("install", "uninstall"):
        assert client.post(f"/api/app/shims/{action}", json={}).status_code == 409
    assert home["calls"] == []


@pytest.mark.parametrize("address", ["127.0.0.1", "203.0.113.9"])
def test_the_commands_come_when_the_user_asks_for_them(home, address):
    client = _client(address)
    before = client.get("/api/app/shims").json()
    assert (before["supported"], before["mode"]) == (True, shims.MODE_RUNTIME)
    assert (before["installed"], before["on_path"]) == ([], False)

    without = client.post("/api/app/shims/install", json={"add_to_path": False}).json()
    assert without["installed"] == before["commands"]
    assert without["on_path"] is False and home["calls"] == []
    after = client.post("/api/app/shims/install", json={"add_to_path": True}).json()
    assert after["on_path"] is True
    assert home["calls"] == [("add", shims.build_plan().target_dir)]
    assert client.get("/api/app/shims").json()["installed"] == before["commands"]


def test_uninstall_removes_only_our_wrappers_and_the_path_entry(home, tmp_path):
    client = _client()
    client.post("/api/app/shims/install", json={"add_to_path": True})
    plan = shims.build_plan()
    foreign = shims.shim_path(plan, "kt")
    foreign.unlink()
    foreign.write_text("someone else's kt\n", encoding="utf-8")

    body = client.post(
        "/api/app/shims/uninstall", json={"remove_from_path": True}
    ).json()

    assert body["removed"] == ["kt-ui", "kt-cli", "kt-tui", "kt-link"]
    assert foreign.read_text(encoding="utf-8") == "someone else's kt\n"
    assert body["on_path"] is False
    assert home["calls"][-1][0] == "remove"


def test_pip_installs_on_windows_are_pointed_at_pipx(home, monkeypatch):
    monkeypatch.delenv("KT_PYTHON")
    monkeypatch.setattr(shims.platform, "system", lambda: "Windows")
    monkeypatch.setattr(shims, "in_bundle", lambda: False)

    client = _client()

    assert client.get("/api/app/shims").json()["supported"] is False
    assert client.post("/api/app/shims/install", json={}).status_code == 409
