"""The files a session made, given out or named."""

import io

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from kohakuterrarium.api import deps
from kohakuterrarium.api.answers.errors import kt_error_handler
from kohakuterrarium.api.routes.persistence import artifacts as art_mod
from kohakuterrarium.errors import KTError
from tests.helpers.network.local_server import serving


def _app() -> FastAPI:
    app = FastAPI()
    app.include_router(art_mod.router, prefix="/sessions")
    return app


def test_a_card_gets_a_large_picture_small_and_the_rest_as_it_is(monkeypatch, tmp_path):
    folder = tmp_path / "s.artifacts"
    folder.mkdir()
    large = Image.effect_noise((1600, 800), 90)
    large.save(folder / "large.png")
    Image.new("RGB", (900, 900), "red").save(folder / "light.png")
    large.save(folder / "moves.gif", save_all=True, append_images=[large.rotate(180)])
    (folder / "broken.png").write_bytes(b"x" * 400_000)
    (folder / "clip.mp4").write_bytes(b"x" * 400_000)
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    client = TestClient(_app())

    def small(name):
        answer = client.get(f"/sessions/s/artifacts/{name}", params={"small": True})
        assert answer.status_code == 200
        return answer.content

    with Image.open(io.BytesIO(small("large.png"))) as shown:
        assert (shown.format, shown.size) == ("WEBP", (720, 360))
    for name in ("light.png", "moves.gif", "broken.png", "clip.mp4"):
        assert small(name) == (folder / name).read_bytes(), name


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


def test_the_place_of_a_file_is_told_only_inside_the_folder_of_the_session(
    monkeypatch, tmp_path
):
    made = tmp_path / "sess.artifacts" / "generated_images" / "cat.png"
    made.parent.mkdir(parents=True)
    made.write_bytes(b"PNG")
    (tmp_path / "secret.png").write_bytes(b"SECRET")
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    app = _app()
    app.add_exception_handler(KTError, kt_error_handler)
    client = TestClient(app)
    found = client.get("/sessions/sess/artifact-path/generated_images/cat.png")
    assert found.json() == {"path": str(made.resolve())}
    escaped = client.get("/sessions/sess/artifact-path/..%2fsecret.png")
    assert escaped.status_code == 400
    assert "path" not in escaped.json()


@pytest.fixture(scope="module")
def odd_names(tmp_path_factory):
    """A real server, which decodes an address once; a test client does it twice."""
    folder = tmp_path_factory.mktemp("odd")
    made = folder / "s.artifacts"
    (made / "a").mkdir(parents=True)
    for name in ("a b", "a%b", "100%", "a#b", "\u00e9", "a%20b", "a/b", "%2e%2e%2fs"):
        (made / f"{name}.png").write_bytes(name.encode())
    (folder / "secret.png").write_bytes(b"SECRET")
    app = _app()
    app.add_exception_handler(KTError, kt_error_handler)
    app.dependency_overrides[deps.resolve_request_session_dir] = lambda: folder
    with serving(app) as address:
        yield f"{address}/sessions/s/artifacts"


@pytest.mark.parametrize(
    "asked, found",
    [
        ("a%20b.png", "a b"),
        ("a%25b.png", "a%b"),
        ("100%25.png", "100%"),
        ("a%23b.png", "a#b"),
        ("%C3%A9.png", "\u00e9"),
        ("a%252520b.png", "a%20b"),
        ("a%252fb.png", "a/b"),
        ("%25252e%25252e%25252fs.png", "%2e%2e%2fs"),
        ("..%2fsecret.png", None),
        ("%2e%2e%2fsecret.png", None),
        ("%252e%252e%252fsecret.png", None),
    ],
)
def test_a_name_with_signs_of_an_address_is_one_file_and_no_way_out(
    odd_names, asked, found
):
    answer = httpx.get(f"{odd_names}/{asked}", timeout=20)
    expected = (400, None) if found is None else (200, found.encode())
    assert (answer.status_code, answer.content if found else None) == expected
    assert b"SECRET" not in answer.content
