"""The files a session made, given out or named."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api import deps
from kohakuterrarium.api.errors import kt_error_handler
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.dependencies import get_optional_user
from kohakuterrarium.api.routes.persistence import artifacts as art_mod
from kohakuterrarium.errors import KTError


def _app() -> FastAPI:
    app = FastAPI()
    app.include_router(art_mod.router, prefix="/sessions")
    return app


def test_serves_exact_retained_namespace_without_session_file(monkeypatch, tmp_path):
    artifact = (
        tmp_path / "graph_demo_deadbeef.artifacts" / "generated_videos" / "clip.mp4"
    )
    artifact.parent.mkdir(parents=True)
    artifact.write_bytes(b"retained")
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))

    response = TestClient(_app()).get(
        "/sessions/graph_demo_deadbeef/artifacts/generated_videos/clip.mp4"
    )

    assert response.status_code == 200
    assert response.content == b"retained"


def test_a_session_in_a_newer_file_shows_what_it_made_since(monkeypatch, tmp_path):
    made = {
        "s.artifacts": {"early.png": b"early", "page.html": b"first"},
        "s.kohakutr.artifacts": {"late.png": b"late", "page.html": b"second"},
    }
    for folder, files in made.items():
        (tmp_path / folder).mkdir()
        for name, data in files.items():
            (tmp_path / folder / name).write_bytes(data)
    for name in ("s.kohakutr", "s.kohakutr-v4"):
        (tmp_path / name).touch()
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    client = TestClient(_app())

    for name in ("s", "s.kohakutr"):
        shown = {
            file: client.get(f"/sessions/{name}/artifacts/{file}").content
            for file in ("early.png", "late.png", "page.html")
        }
        assert shown == {
            "early.png": b"early",
            "late.png": b"late",
            "page.html": b"second",
        }


def test_requires_login_when_user_isolation_is_required(monkeypatch, tmp_path):
    artifact = tmp_path / "sess.artifacts" / "cat.png"
    artifact.parent.mkdir()
    artifact.write_bytes(b"PNG")
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    app = _app()
    app.state.auth_config = AuthConfig(multi_user="required")
    app.state.scopes = object()
    app.dependency_overrides[get_optional_user] = lambda: None
    response = TestClient(app).get("/sessions/sess/artifact-path/cat.png")
    assert response.status_code == 401
    assert "path" not in response.json()


def test_resolves_only_the_request_namespace(monkeypatch, tmp_path):
    shared = tmp_path / "shared"
    owned = tmp_path / "owned"
    for directory in (shared, owned):
        artifact = directory / "sess.artifacts" / "cat.png"
        artifact.parent.mkdir(parents=True)
        artifact.write_bytes(b"PNG")
    monkeypatch.setenv("KT_SESSION_DIR", str(shared))
    app = _app()
    app.add_exception_handler(KTError, kt_error_handler)
    app.dependency_overrides[deps.resolve_request_session_dir] = lambda: owned
    client = TestClient(app)
    found = client.get("/sessions/sess/artifact-path/cat.png")
    assert found.json() == {
        "path": str((owned / "sess.artifacts" / "cat.png").resolve())
    }
    (owned / "sess.artifacts" / "cat.png").unlink()
    (owned / "sess.artifacts").rmdir()
    (shared / "sess.kohakutr").touch()
    missing = client.get("/sessions/sess/artifact-path/cat.png")
    assert missing.status_code == 404
    assert "path" not in missing.json()


@pytest.mark.parametrize("route", ["artifacts", "artifact-path"])
def test_only_what_lies_in_the_folder_of_the_session_is_found(
    monkeypatch, tmp_path, route
):
    made = tmp_path / "sess.artifacts" / "generated_images" / "cat.png"
    made.parent.mkdir(parents=True)
    made.write_bytes(b"PNG")
    (tmp_path / "secret.png").write_bytes(b"SECRET")
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    app = _app()
    app.add_exception_handler(KTError, kt_error_handler)
    client = TestClient(app)
    found = client.get(f"/sessions/sess/{route}/generated_images/cat.png")
    if route == "artifacts":
        assert found.content == b"PNG"
    else:
        assert found.json() == {"path": str(made.resolve())}
    escaped = client.get(f"/sessions/sess/{route}/..%2fsecret.png")
    assert escaped.status_code == 400
    assert "SECRET" not in escaped.text and "path" not in escaped.json()
