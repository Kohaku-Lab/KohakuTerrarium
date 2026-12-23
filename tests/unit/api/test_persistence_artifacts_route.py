"""Unit tests for :mod:`kohakuterrarium.api.routes.persistence.artifacts`."""

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from kohakuterrarium.api import deps
from kohakuterrarium.api.errors import kt_error_handler
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.dependencies import get_optional_user
from kohakuterrarium.api.routes.persistence import artifacts as art_mod
from kohakuterrarium.api.session_folders import SessionFolders
from kohakuterrarium.errors import KTError


def _app() -> FastAPI:
    app = FastAPI()
    app.include_router(art_mod.router, prefix="/sessions")
    return app


class TestArtifactRoute:
    def test_serves_file(self, monkeypatch, tmp_path):
        f = tmp_path / "img.png"
        f.write_bytes(b"PNG-RAW")
        monkeypatch.setattr(art_mod, "_resolve_artifact", lambda *_args: f)
        client = TestClient(_app())
        resp = client.get("/sessions/sess/artifacts/img.png")
        assert resp.status_code == 200
        assert resp.content == b"PNG-RAW"

    def test_video_supports_mime_and_byte_ranges(self, monkeypatch, tmp_path):
        video = tmp_path / "clip.mp4"
        video.write_bytes(b"0123456789")
        monkeypatch.setattr(art_mod, "_resolve_artifact", lambda *_args: video)
        client = TestClient(_app())

        resp = client.get(
            "/sessions/sess/artifacts/generated_videos/clip.mp4",
            headers={"Range": "bytes=2-5"},
        )

        assert resp.status_code == 206
        assert resp.content == b"2345"
        assert resp.headers["content-type"] == "video/mp4"
        assert resp.headers["content-range"] == "bytes 2-5/10"

    def test_404_on_resolution_failure(self, monkeypatch):
        def boom(*_args):
            raise HTTPException(404, "artifact not found")

        monkeypatch.setattr(art_mod, "_resolve_artifact", boom)
        client = TestClient(_app())
        resp = client.get("/sessions/sess/artifacts/missing.png")
        assert resp.status_code == 404

    def test_400_on_traversal(self, monkeypatch):
        def boom(*_args):
            raise HTTPException(400, "path escapes")

        monkeypatch.setattr(art_mod, "_resolve_artifact", boom)
        client = TestClient(_app())
        # URL-encoded ../escape.txt
        resp = client.get("/sessions/sess/artifacts/escape.txt")
        assert resp.status_code == 400

    def test_resolves_decoded_path(self, monkeypatch, tmp_path):
        captured = []

        def fake(session, decoded, *_folders):
            captured.append(decoded)
            f = tmp_path / "a.bin"
            f.write_bytes(b"x")
            return f

        monkeypatch.setattr(art_mod, "_resolve_artifact", fake)
        client = TestClient(_app())
        # URL-encoded "a b.png"
        resp = client.get("/sessions/sess/artifacts/a%20b.png")
        assert resp.status_code == 200
        assert captured == ["a b.png"]

    def test_serves_exact_retained_namespace_without_session_file(
        self, monkeypatch, tmp_path
    ):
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

    def test_a_session_in_a_newer_file_shows_what_it_made_since(
        self, monkeypatch, tmp_path
    ):
        made = {
            "s.artifacts": {"early.png": b"early", "page.html": b"first"},
            "s.kohakutr.artifacts": {"late.png": b"late", "page.html": b"second"},
        }
        for folder, files in made.items():
            (tmp_path / folder).mkdir()
            for name, data in files.items():
                (tmp_path / folder / name).write_bytes(data)
        for name in ("s.kohakutr", "s.kohakutr.v4"):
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


class TestArtifactPathRoute:
    def test_requires_login_when_user_isolation_is_required(
        self, monkeypatch, tmp_path
    ):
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

    def test_resolves_only_the_request_namespace(self, monkeypatch, tmp_path):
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

    def test_reports_absolute_path_and_rejects_traversal(self, monkeypatch, tmp_path):
        artifact = tmp_path / "sess.artifacts" / "generated_images" / "cat.png"
        artifact.parent.mkdir(parents=True)
        artifact.write_bytes(b"PNG")
        (tmp_path / "secret.png").write_bytes(b"SECRET")
        monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
        app = _app()
        app.add_exception_handler(KTError, kt_error_handler)
        client = TestClient(app)

        app.dependency_overrides[deps.resolve_request_session_dir] = lambda: tmp_path
        found = client.get("/sessions/sess/artifact-path/generated_images/cat.png")
        escaped = client.get("/sessions/sess/artifact-path/..%2fsecret.png")

        assert found.status_code == 200
        assert found.json() == {"path": str(artifact.resolve())}
        assert escaped.status_code == 400
        assert "path" not in escaped.json()


class TestResolveArtifactHelper:
    def test_uses_session_dir(self, monkeypatch, tmp_path):
        # Stub the underlying resolvers to capture how _resolve_artifact
        # composes them.
        captured = []

        def fake_dir(name, sess_dir, **_options):
            captured.append(("dir", name, sess_dir))
            return tmp_path / "artifacts"

        def fake_file(artifacts, filepath):
            captured.append(("file", artifacts, filepath))
            return tmp_path / "result.bin"

        monkeypatch.setattr(art_mod, "resolve_artifacts_dir", fake_dir)
        monkeypatch.setattr(art_mod, "resolve_artifact_file", fake_file)
        monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
        out = art_mod._resolve_artifact("sess", "rel.png", SessionFolders(tmp_path))
        assert out == tmp_path / "result.bin"
        # Both helpers got called in order.
        assert [c[0] for c in captured] == ["dir", "file"]
        assert captured[0] == ("dir", "sess", tmp_path)
