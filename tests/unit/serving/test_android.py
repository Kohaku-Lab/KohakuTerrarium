"""The Android host: the port it tells the Java service, and how it ends."""

import types

import pytest

from kohakuterrarium.api import app as api_app
from kohakuterrarium.serving import android
from kohakuterrarium.serving import web as serving_web


@pytest.fixture
def host(monkeypatch, tmp_path):
    """Run the launcher over a stand-in for uvicorn's start; returns (exit code, port asked)."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("KT_PORT_FILE", str(tmp_path / "service" / "port.txt"))
    monkeypatch.setattr(api_app, "create_app", lambda **_kwargs: object())
    asked = []

    def run(start):
        def fake_start(_app, *, requested_port, **_kwargs):
            asked.append(requested_port)
            return start(requested_port)

        monkeypatch.setattr(serving_web, "start_uvicorn_with_port_fallback", fake_start)
        return android.main(), asked[-1]

    return run


def test_the_port_that_was_bound_replaces_the_one_of_the_last_run(
    host, monkeypatch, tmp_path
):
    monkeypatch.setenv("KT_SERVE_PORT", "9000")
    stale = tmp_path / "service" / "port.txt"
    stale.parent.mkdir()
    stale.write_text("99999\n", encoding="utf-8")

    done = types.SimpleNamespace(should_exit=True)
    assert host(lambda port: (done, port + 2)) == (0, 9000)

    assert stale.read_bytes().strip() == b"9002"
    assert [entry.name for entry in stale.parent.iterdir()] == ["port.txt"]


def test_a_failed_start_tells_no_port(host, tmp_path):
    def start(_port):
        raise RuntimeError("no port")

    assert host(start)[0] == 1
    assert not (tmp_path / "service").exists()
