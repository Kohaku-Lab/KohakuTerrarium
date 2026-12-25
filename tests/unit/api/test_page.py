"""The page of a server: its own files, and the page itself for every other address."""

import asyncio
import os
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import _mount_spa, create_app
from tests.helpers.loop_witness import LoopWitness

PAGE = "<!doctype html><html>the page</html>"


@pytest.fixture
def web(tmp_path):
    folder = tmp_path / "web"
    (folder / "assets").mkdir(parents=True)
    (folder / "index.html").write_text(PAGE, encoding="utf-8")
    (folder / "favicon.ico").write_bytes(b"\x00\x00\x01\x00")
    (folder / "assets" / "app.js").write_text("// app", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("secret", encoding="utf-8")
    return folder


@pytest.mark.parametrize(
    "url", ["/", "/sessions/abc", "/../secret.txt", "/%2e%2e/secret.txt"]
)
def test_the_page_answers_and_is_asked_for_again_each_time(web, url):
    answer = TestClient(create_app(static_dir=web)).get(url)
    assert (answer.status_code, answer.text) == (200, PAGE)
    assert answer.headers["cache-control"] == "no-cache"


@pytest.mark.skipif(os.name != "nt", reason="Windows signs in to network folders")
@pytest.mark.parametrize("url", ["/%5C%5Cfar%5Cshare%5Ca", "/assets/%5C%5Cfar%5Cs%5Ca"])
def test_an_address_opens_no_network_folder(web, monkeypatch, url):
    looked, look = [], os.stat
    monkeypatch.setattr(
        os,
        "stat",
        lambda path, *a, **more: looked.append(str(path)) or look(path, *a, **more),
    )
    TestClient(create_app(static_dir=web)).get(url)
    assert not [path for path in looked if "far" in path]


def test_a_file_is_sent_as_it_is_and_the_api_never_answers_with_the_page(web):
    client = TestClient(create_app(static_dir=web))
    assert client.get("/favicon.ico").content == b"\x00\x00\x01\x00"
    script = client.get("/assets/app.js")
    assert script.text == "// app" and script.headers["cache-control"] != "no-cache"
    for method in ("GET", "POST"):
        answer = client.request(method, "/api/not-in-this-version")
        assert answer.status_code == 404
        assert answer.headers["X-KT-Unknown-Route"]


def test_a_server_without_a_built_page_serves_none(tmp_path):
    client = TestClient(create_app(static_dir=tmp_path / "missing"))
    assert client.get("/sessions/abc").status_code == 404


async def test_the_disk_is_read_off_the_loop(web, monkeypatch):
    witness = LoopWitness(asyncio.get_running_loop())
    is_file = Path.is_file

    def observed(self):
        if self.is_relative_to(web):
            witness.observe()
        return is_file(self)

    app = FastAPI()
    _mount_spa(app, web)
    monkeypatch.setattr(Path, "is_file", observed)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://kt") as client:
        assert (await client.get("/favicon.ico")).status_code == 200
    assert witness.never_blocked
