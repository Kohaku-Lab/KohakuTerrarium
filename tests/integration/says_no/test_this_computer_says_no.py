"""Integration test for a computer that says no: files, folders and drives.

A person sets KT up and works while the settings cannot be written or read, the session
folder is closed and the working folder goes away. Each is told as what it means, nothing
that was saved is lost, and the same step works once the computer allows it again.
"""

import os
import shutil
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.cli import main
from kohakuterrarium.testing.llm_seam import real_llm_providers
from kohakuterrarium.utils.config_dir import config_dir
from tests.helpers.models.fake_model_server import Answer, fake_model_server

pytestmark = [
    pytest.mark.timeout(120),
    pytest.mark.skipif(
        os.name == "posix" and os.geteuid() == 0, reason="root may write everywhere"
    ),
]


@contextmanager
def _unwritable(file: Path) -> Iterator[None]:
    """The file is read-only; on POSIX that is up to its folder."""
    place, closed = (file, 0o444) if os.name == "nt" else (file.parent, 0o500)
    before = place.stat().st_mode
    place.chmod(closed)
    try:
        yield
    finally:
        place.chmod(before)


@pytest.fixture
def client(monkeypatch, tmp_path) -> Iterator[TestClient]:
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    monkeypatch.setenv("KT_SESSION_SUMMARY_SOURCE", "off")
    monkeypatch.chdir(tmp_path)
    set_service(None)
    with real_llm_providers(), TestClient(create_app()) as test_client:
        yield test_client
    set_service(None)


def _refused(answer, file: Path) -> None:
    """The answer names the file, and says so in the language of any page."""
    body = answer.json()
    assert answer.status_code == 503, body
    assert body["code"] == "denied" and str(file) in body["detail"]
    assert set(body["said"]) == {"zh-TW", "zh-CN", "ja", "ko", "de"}
    assert all(str(file) in said for said in body["said"].values())


def test_each_refusal_is_told_and_the_step_works_later(
    client, tmp_path, monkeypatch, capsys
):
    def key(value: str):
        body = {"provider": "acme", "key": value}
        return client.post("/api/settings/keys", json=body)

    with fake_model_server() as model:
        backend = {"name": "acme", "backend_type": "openai", "base_url": model.base_url}
        profile = {"name": "think", "model": "m", "provider": "acme"}
        assert client.post("/api/settings/backends", json=backend).status_code == 200
        assert key("first").status_code == 200
        made = client.post("/api/settings/profiles", json=profile)
        assert made.status_code == 200, made.text

        # A key and a model that cannot be saved: the old ones stay.
        keys, models = (
            config_dir() / "api_keys.yaml",
            config_dir() / "llm_profiles.yaml",
        )
        before = keys.read_bytes(), models.read_bytes()
        with _unwritable(keys):
            _refused(key("second"), keys)
        with _unwritable(models):
            _refused(client.post("/api/settings/backends", json=backend), models)
            # A command says it in a line, without a traceback.
            monkeypatch.setattr(sys, "argv", ["kt", "model", "default", "acme/think"])
            assert main() == 1
            assert str(models) in capsys.readouterr().err
        assert (keys.read_bytes(), models.read_bytes()) == before
        assert key("second").status_code == 200

        # A session is not begun in a folder that is not there.
        clerk = tmp_path / "clerk"
        clerk.mkdir()
        (clerk / "config.yaml").write_text(
            "name: clerk\nsystem_prompt: You help.\ncontroller: {llm: acme/think}\n"
            "tools: [bash]\n",
            encoding="utf-8",
        )
        work = tmp_path / "work"
        work.mkdir()
        start = {"config_path": str(clerk), "name": "clerk", "pwd": str(work)}
        gone = client.post(
            "/api/sessions/active/agents", json=start | {"pwd": str(tmp_path / "no")}
        )
        assert (
            gone.status_code == 400
            and str(tmp_path / "no") in gone.json()["said"]["de"]
        )

        # The working folder goes away and comes back: one line each time it is missing.
        made = client.post("/api/sessions/active/agents", json=start).json()
        at = f"/api/sessions/{made['session_id']}/creatures/{made['agent_id']}"

        def ask() -> list[str]:
            model.script.append(Answer("Yes."))
            assert client.post(f"{at}/chat", json={"message": "?"}).status_code == 200
            events = client.get(f"{at}/history").json()["events"]
            notes = [e for e in events if e["type"] == "file_note"]
            return [e["folder"] for e in notes if e["kind"] == "folder_gone"]

        assert ask() == []
        shutil.move(work, tmp_path / "elsewhere")
        assert ask() == ask() == [str(work)]
        shutil.move(tmp_path / "elsewhere", work)
        assert ask() == [str(work)]
        shutil.move(work, tmp_path / "elsewhere")
        assert ask() == [str(work)] * 2
