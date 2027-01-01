"""A server whose ``config.toml`` nobody can read lets nobody in whom it kept out."""

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.config import load_auth_config
from kohakuterrarium.api.auth.config_write import write_auth_section
from kohakuterrarium.api.auth.gates import only_here
from kohakuterrarium.api.started import server_address_lines

PATH = "/api/audit"
BROKEN = '[auth]\nhost_token = "secret\n'


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(only_here, "_LOOK_EVERY_S", 0)
    return tmp_path / "config.toml"


def _here(app, **more):
    return TestClient(
        app, base_url="http://127.0.0.1:8001", client=("127.0.0.1", 5), **more
    )


def _elsewhere(app, **more):
    return TestClient(
        app, base_url="http://192.168.1.5:8001", client=("192.168.1.9", 5), **more
    )


def _findings(app):
    found = _here(app).get("/api/audit").json()["findings"]
    return {one["id"]: one["meaning"] for one in found}


def test_settings_that_were_read_once_go_on(config):
    write_auth_section({"host_token": "secret"})
    config.write_text(BROKEN, encoding="utf-8")
    app = create_app()
    assert _here(app).get(PATH).status_code == 200
    assert _elsewhere(app).get(PATH).status_code == 401
    token = {"Authorization": "Bearer secret"}
    assert _elsewhere(app, headers=token).get(PATH).status_code == 200
    assert "line 2" in _findings(app)["settings.login_kept"]
    assert any("line 2" in row for row in server_address_lines(app, "0.0.0.0", 8001))

    # A change of one setting makes the file whole with all of them.
    write_auth_section({"contact": "Kim"})
    now = load_auth_config()
    assert (now.host_token, now.contact, now.unread) == ("secret", "Kim", "")


@pytest.mark.parametrize("fault", ["text", "folder", "no section"])
def test_without_them_only_this_computer_is_answered(config, fault):
    if fault == "folder":
        config.mkdir()
    else:
        config.write_text(BROKEN if fault == "text" else "auth = 3\n", encoding="utf-8")
    app = create_app()
    assert _here(app).get(PATH).status_code == 200
    assert "settings.login_unknown" in _findings(app)
    refused = _elsewhere(app).get(PATH)
    assert refused.status_code == 503
    assert refused.json()["detail"]["error"] == "settings_unread"
    # Through a tunnel it comes from this computer, under another name.
    tunnel = {"Host": "kt.example.com"}
    assert _here(app, headers=tunnel).get("/").status_code in (403, 503)
    assert _elsewhere(app).get("/healthz").status_code == 200


@pytest.mark.parametrize(
    ("line", "error"),
    [
        ('host_token = "secret"', "unauthorized"),
        ('multi_user = "required"', "auth_required"),
    ],
)
def test_it_ends_once_the_file_is_correct(config, line, error):
    config.write_text(BROKEN, encoding="utf-8")
    app = create_app()
    with _elsewhere(app) as client:
        assert client.get(PATH).status_code == 503
        config.write_text(f"[auth]\n{line}\n", encoding="utf-8")
        answer = client.get(PATH)
        assert answer.status_code == 401
        assert error in answer.text
        assert app.state.auth_config == load_auth_config()
