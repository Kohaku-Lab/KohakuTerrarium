"""Hashed build output: compressed for clients that accept it, cached for good."""

import gzip
import os

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.answers.static_assets import IMMUTABLE, accepts_encoding
from kohakuterrarium.api.app import _mount_spa
from tests.helpers.system.type_registry import written_types  # noqa: F401

SCRIPT = "export const words = 'lorem ipsum dolor sit amet';\n" * 200


@pytest.fixture
def assets(tmp_path):
    folder = tmp_path / "web" / "assets"
    folder.mkdir(parents=True)
    (folder.parent / "index.html").write_text("<!doctype html>", encoding="utf-8")
    (folder / "app-abc123.js").write_bytes(SCRIPT.encode())
    (folder / "tiny-abc123.js").write_bytes(b"export {}")
    (folder / "face-abc123.woff2").write_bytes(b"\x00" * 4096)
    return folder


@pytest.fixture
def client(assets):
    app = FastAPI()
    _mount_spa(app, assets.parent)
    return TestClient(app)


def _raw(client, url, **headers):
    """Response with its body bytes as sent, not decoded by the client."""
    with client.stream("GET", url, headers=headers) as resp:
        return resp, b"".join(resp.iter_raw())


def test_script_is_gzipped_for_a_client_that_accepts_it(client):
    resp, body = _raw(client, "/assets/app-abc123.js", **{"Accept-Encoding": "gzip"})
    assert resp.headers["content-encoding"] == "gzip"
    assert gzip.decompress(body) == SCRIPT.encode()
    assert int(resp.headers["content-length"]) == len(body) < len(SCRIPT) / 10
    assert "javascript" in resp.headers["content-type"]
    assert resp.headers["vary"].lower() == "accept-encoding"
    assert resp.headers["cache-control"] == IMMUTABLE


@pytest.mark.parametrize("accept", ["identity", "br", "gzip;q=0"])
def test_script_is_plain_for_a_client_that_does_not_accept_gzip(client, accept):
    resp, body = _raw(client, "/assets/app-abc123.js", **{"Accept-Encoding": accept})
    assert "content-encoding" not in resp.headers
    assert body == SCRIPT.encode()
    assert resp.headers["vary"].lower() == "accept-encoding"


def test_range_request_gets_the_plain_bytes_asked_for(client):
    headers = {"Accept-Encoding": "gzip", "Range": "bytes=0-9"}
    resp, body = _raw(client, "/assets/app-abc123.js", **headers)
    assert resp.status_code == 206
    assert "content-encoding" not in resp.headers
    assert body == SCRIPT.encode()[:10]


@pytest.mark.parametrize("name", ["tiny-abc123.js", "face-abc123.woff2"])
def test_small_and_already_compressed_files_are_sent_as_they_are(client, name, assets):
    resp, body = _raw(client, f"/assets/{name}", **{"Accept-Encoding": "gzip"})
    assert "content-encoding" not in resp.headers
    assert body == (assets / name).read_bytes()
    assert resp.headers["cache-control"] == IMMUTABLE


def test_revalidation_with_the_gzipped_etag_is_a_304(client):
    first, _ = _raw(client, "/assets/app-abc123.js", **{"Accept-Encoding": "gzip"})
    again, body = _raw(
        client,
        "/assets/app-abc123.js",
        **{"Accept-Encoding": "gzip", "If-None-Match": first.headers["etag"]},
    )
    assert again.status_code == 304
    assert body == b""


def test_a_rewritten_file_is_compressed_again(client, assets):
    _raw(client, "/assets/app-abc123.js", **{"Accept-Encoding": "gzip"})
    target = assets / "app-abc123.js"
    changed = SCRIPT.upper().encode()
    target.write_bytes(changed)
    os.utime(target, ns=(1, 1))
    _, body = _raw(client, "/assets/app-abc123.js", **{"Accept-Encoding": "gzip"})
    assert gzip.decompress(body) == changed


def test_a_missing_asset_is_not_cached(client):
    resp = client.get("/assets/gone-abc123.js")
    assert resp.status_code == 404
    assert "cache-control" not in resp.headers


@pytest.mark.parametrize(
    ("header", "accepted"),
    [
        ("gzip, deflate, br", True),
        ("br;q=1.0, GZIP;q=0.5", True),
        ("*", True),
        ("*, gzip;q=0", False),
        ("gzip;q=bad", False),
        ("", False),
    ],
)
def test_accepts_encoding(header, accepted):
    assert accepts_encoding(header, "gzip") is accepted


def test_a_brotli_copy_goes_to_a_client_that_accepts_it(client, assets):
    packed = b"packed by the build"
    (assets / "app-abc123.js.br").write_bytes(packed)
    url = "/assets/app-abc123.js"
    browser = {"Accept-Encoding": "gzip, deflate, br, zstd"}
    resp, body = _raw(client, url, **browser)
    assert (resp.headers["content-encoding"], body) == ("br", packed)
    assert resp.headers["content-length"] == str(len(packed))
    assert "javascript" in resp.headers["content-type"]
    assert resp.headers["vary"].lower() == "accept-encoding"
    assert resp.headers["cache-control"] == IMMUTABLE

    again, body = _raw(
        client, url, **browser, **{"If-None-Match": resp.headers["etag"]}
    )
    assert (again.status_code, body) == (304, b"")
    resp, body = _raw(client, url, **browser, Range="bytes=0-9")
    assert (resp.status_code, body) == (206, SCRIPT.encode()[:10])
    resp, _ = _raw(client, url, **{"Accept-Encoding": "gzip"})
    assert resp.headers["content-encoding"] == "gzip"


def test_a_file_without_a_brotli_copy_is_gzipped(client):
    resp, _ = _raw(client, "/assets/app-abc123.js", **{"Accept-Encoding": "br, gzip"})
    assert resp.headers["content-encoding"] == "gzip"


@pytest.mark.parametrize("accept", ["identity", "gzip", "br"])
def test_the_registry_of_the_machine_does_not_choose_the_types(
    client, assets, written_types, accept  # noqa: F811
):
    (assets / "app-abc123.js.br").write_bytes(b"packed by the build")
    (assets / "look-abc123.css").write_text("body{}" * 500, encoding="utf-8")
    (assets / "face-abc123.svg").write_text("<svg/>" * 500, encoding="utf-8")
    kinds = {
        name: _raw(client, f"/assets/{name}", **{"Accept-Encoding": accept})[0].headers[
            "content-type"
        ]
        for name in ("app-abc123.js", "look-abc123.css", "face-abc123.svg")
    }
    assert kinds == {
        "app-abc123.js": "text/javascript; charset=utf-8",
        "look-abc123.css": "text/css; charset=utf-8",
        "face-abc123.svg": "image/svg+xml",
    }


def test_nor_those_of_the_files_beside_them(
    client, assets, written_types  # noqa: F811
):
    shared = assets.parent / "ext-shared" / "vendor"
    shared.mkdir(parents=True)
    (shared / "element-plus.mjs").write_text("export {}", encoding="utf-8")
    (assets.parent / "kohaku-icon.png").write_bytes(b"\x89PNG")
    for url, kind in {
        "/": "text/html",
        "/some/page": "text/html",
        "/ext-shared/vendor/element-plus.mjs?v=1": "text/javascript",
        "/kohaku-icon.png": "image/png",
    }.items():
        assert client.get(url).headers["content-type"].split(";")[0] == kind, url
