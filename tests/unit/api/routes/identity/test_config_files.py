"""The files of the settings, edited as text."""

import os

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.routes.identity import config_files as cf_mod


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    app = FastAPI()
    app.state.lab_mode = "standalone"
    app.include_router(cf_mod.router, prefix="/api/settings")
    return app


@pytest.fixture
def client(app):
    return TestClient(app)


def test_a_file_is_written_as_it_was_seen(client, tmp_path):
    url = "/api/settings/config-files"
    listed = {row["name"]: row for row in client.get(url).json()}
    assert not listed["api_keys"]["exists"]
    seen = client.get(f"{url}/api_keys/content").json()
    assert (seen["content"], seen["kind"]) == ("", "yaml")
    note = "# " + "x" * 1_200_000 + "\nopenai: a\n"
    new = {"content": note, "sha256_expected": seen["sha256"]}
    assert client.put(f"{url}/api_keys/content", json=new).status_code == 200
    assert client.get(f"{url}/api_keys/content").json()["content"] == note
    # Somebody else wrote it since.
    late = {"content": "openai: b\n", "sha256_expected": "0" * 64}
    assert client.put(f"{url}/api_keys/content", json=late).status_code == 409
    assert (tmp_path / "api_keys.yaml").read_text(encoding="utf-8") == note
    assert client.get(f"{url}/ghost/content").status_code == 404
    if os.name == "posix":
        assert (tmp_path / "api_keys.yaml").stat().st_mode & 0o077 == 0


@pytest.mark.parametrize(
    "name, content, words",
    [
        ("api_keys", "openai:\n\t- malformed: [unclosed", "YAML parse"),
        ("app-settings", "{ not valid json", "JSON parse"),
        ("drive-settings", "runtime:\n  enabled: not-a-bool\n", "schema error"),
        ("drive-settings", "schema_version: 1\nruntime:\n  enabled: true\n", None),
    ],
)
def test_a_file_that_kt_could_not_read_is_not_written(client, name, content, words):
    url = f"/api/settings/config-files/{name}/content"
    seen = client.get(url).json()
    body = {"content": content, "sha256_expected": seen["sha256"]}
    answer = client.put(url, json=body)
    if words is None:
        assert answer.status_code == 200, answer.text
        assert "enabled: true" in client.get(url).json()["content"]
    else:
        assert answer.status_code == 400 and words in answer.json()["detail"]
        assert client.get(url).json()["content"] == seen["content"]
