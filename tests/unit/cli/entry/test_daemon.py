"""Unit tests for :mod:`kohakuterrarium.cli.entry.daemon`."""

import httpx
import pytest

from kohakuterrarium.cli.entry import daemon

URL = "http://127.0.0.1:8001"


@pytest.fixture
def older_server(monkeypatch):
    """A running server of an older version; returns the list of stops."""
    stops = []
    info = {"url": URL, "version": "0.0.1", "started": False}
    monkeypatch.setattr(daemon, "ensure_server", lambda: info)
    monkeypatch.setattr(daemon, "serve_stop_cli", stops.append)
    return stops


def _answer(monkeypatch, status, body):
    _answered_by(monkeypatch, lambda _: httpx.Response(status, json=body))


def _answered_by(monkeypatch, answer):
    way = httpx.MockTransport(answer)
    ask = lambda url, seconds: httpx.Client(base_url=url, transport=way)  # noqa: E731
    monkeypatch.setattr(daemon._servers, "ask", ask)


def test_an_idle_older_server_is_restarted(older_server, monkeypatch):
    _answer(monkeypatch, 200, [])
    assert daemon.server_for_daemon() == (URL, None)
    assert len(older_server) == 1


@pytest.mark.parametrize(
    "status, body",
    [(200, [{"session_id": "s"}]), (401, {"detail": {"error": "auth_required"}})],
)
def test_a_server_with_sessions_or_a_refusal_is_not_stopped(
    older_server, monkeypatch, status, body
):
    _answer(monkeypatch, status, body)
    url, note = daemon.server_for_daemon()
    assert url == URL and "0.0.1" in note
    assert older_server == []


def test_an_unreachable_listing_does_not_stop_the_server(older_server, monkeypatch):
    def fail(*args, **kwargs):
        raise httpx.ReadTimeout("slow")

    _answered_by(monkeypatch, fail)
    assert daemon.server_for_daemon()[1]
    assert older_server == []
