"""The splash server: the start page, its progress frames, and what a stop closes."""

import json
import socket
from http.client import HTTPConnection
from urllib.parse import urlsplit

import pytest

from kohakuterrarium.launcher.splash_server import SplashServer

PAGE = "<p>starting</p>"


@pytest.fixture
def server(monkeypatch):
    """A Mac without an answer for its own address would wait 35 s for one."""
    monkeypatch.setattr(socket, "getfqdn", lambda *_a: pytest.fail("name looked up"))
    server = SplashServer(page_html=PAGE).start()
    yield server
    server.stop()


def _ask(url: str, method: str = "GET"):
    parts = urlsplit(url)
    connection = HTTPConnection(parts.hostname, parts.port, timeout=2.0)
    try:
        connection.request(method, parts.path)
        response = connection.getresponse()
        return response.status, response.headers, response.read()
    finally:
        connection.close()


def test_the_page_reads_its_progress_from_the_server_it_came_from(server):
    status, headers, body = _ask(server.page_url)
    assert status == 200 and body.decode() == PAGE
    assert headers["Content-Type"].startswith("text/html")
    assert server.endpoint == server.page_url + "progress"

    server.publish("Setting up", percent=5)
    server.publish(percent=42, message="extracting…")
    frame = json.loads(_ask(server.endpoint)[2])
    assert (frame["seq"], frame["phase"], frame["percent"]) == (2, "Setting up", 42)
    assert frame["message"] == "extracting…" and frame["status"] is None


@pytest.mark.parametrize(
    ("method", "path", "status"),
    [("GET", "progress", 200), ("GET", "nothing", 404), ("OPTIONS", "progress", 204)],
)
def test_a_page_of_another_origin_may_read_every_answer(server, method, path, status):
    told, headers, _ = _ask(server.page_url + path, method)
    assert told == status
    assert headers["Access-Control-Allow-Origin"] == "*"


def test_a_stop_closes_every_window_once_even_after_a_failure():
    server = SplashServer()
    closed = []

    def gone():
        closed.append("gone")
        raise RuntimeError("the window is gone")

    server.register_close_callback(gone)
    server.register_close_callback(lambda: closed.append("other"))
    server.stop()
    server.stop()
    assert closed == ["gone", "other"]
