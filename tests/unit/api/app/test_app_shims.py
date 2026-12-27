"""``/api/app/shims``: opt-in terminal command for desktop installs."""

import sys

import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from kohakuterrarium.api.routes.app import shims as app_shims
from kohakuterrarium.hosting.installs import shims

URL = "/api/app/shims"


@pytest.fixture
def on_path(monkeypatch, tmp_path):
    """The folders on the PATH; per-user locations are under ``tmp_path``."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("KT_PYTHON", sys.executable)
    monkeypatch.setenv("KT_BOOTSTRAP_DIR", str(tmp_path / "bootstrap"))
    folders = set()
    monkeypatch.setattr(app_shims, "is_on_user_path", folders.__contains__)
    monkeypatch.setattr(app_shims, "add_to_user_path", folders.add)
    monkeypatch.setattr(app_shims, "remove_from_user_path", folders.discard)
    return folders


@pytest.fixture
def client(on_path):
    app = FastAPI()
    app.include_router(app_shims.router, prefix="/api/app")
    return TestClient(app)


def test_the_commands_come_and_go_when_the_user_asks_for_them(client, on_path):
    before = client.get(URL).json()
    assert (before["supported"], before["mode"]) == (True, shims.MODE_RUNTIME)
    assert (before["installed"], before["on_path"]) == ([], False)

    without = client.post(f"{URL}/install", json={"add_to_path": False}).json()
    assert without["installed"] == before["commands"]
    assert without["on_path"] is False and not on_path
    after = client.post(f"{URL}/install", json={"add_to_path": True}).json()
    plan = shims.build_plan()
    assert after["on_path"] is True and on_path == {plan.target_dir}

    foreign = shims.shim_path(plan, "kt")
    foreign.unlink()
    foreign.write_text("someone else's kt\n", encoding="utf-8")
    gone = client.post(f"{URL}/uninstall", json={"remove_from_path": True}).json()
    assert gone["removed"] == ["kt-ui", "kt-cli", "kt-tui", "kt-link"]
    assert foreign.read_text(encoding="utf-8") == "someone else's kt\n"
    assert gone["on_path"] is False and not on_path


@pytest.mark.parametrize("why", ["source mode", "pipx does it"])
def test_where_it_is_not_for_the_app_to_do(client, on_path, monkeypatch, why):
    actions = ["install"]
    if why == "source mode":
        client.app.state.desktop_source = True
        actions.append("uninstall")
    else:
        monkeypatch.delenv("KT_PYTHON")
        monkeypatch.setattr(shims.platform, "system", lambda: "Windows")
        monkeypatch.setattr(shims, "in_bundle", lambda: False)
    assert client.get(URL).json()["supported"] is False
    for action in actions:
        assert client.post(f"{URL}/{action}", json={}).status_code == 409
    assert not on_path
