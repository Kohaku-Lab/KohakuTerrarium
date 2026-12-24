"""The Android host: the port it tells the Java service, and how it ends."""

import types

import pytest

from kohakuterrarium.api import app as api_app
from kohakuterrarium.launcher import android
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


@pytest.mark.parametrize(
    ("configured", "asked"),
    [(None, 8001), ("", 8001), ("0", 8001), ("9000", 9000)],
    ids=["unset", "empty", "zero", "set"],
)
def test_the_port_that_was_bound_replaces_the_one_of_the_last_run(
    host, monkeypatch, tmp_path, configured, asked
):
    monkeypatch.delenv("KT_SERVE_PORT", raising=False)
    if configured is not None:
        monkeypatch.setenv("KT_SERVE_PORT", configured)
    stale = tmp_path / "service" / "port.txt"
    stale.parent.mkdir()
    stale.write_text("99999\n", encoding="utf-8")

    done = types.SimpleNamespace(should_exit=True)
    assert host(lambda port: (done, port + 2)) == (0, asked)

    assert int(stale.read_bytes().strip()) == asked + 2
    assert [entry.name for entry in stale.parent.iterdir()] == ["port.txt"]


def test_the_marker_of_the_service_stops_the_server(host, monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    (tmp_path / "shutdown").touch()
    server = types.SimpleNamespace(should_exit=False)
    assert host(lambda port: (server, port))[0] == 0
    assert server.should_exit


@pytest.mark.parametrize(
    ("error", "code"), [(RuntimeError("no port"), 1), (KeyboardInterrupt(), 0)]
)
def test_a_failed_start_tells_no_port(host, tmp_path, error, code):
    def start(_port):
        raise error

    assert host(start)[0] == code
    assert not (tmp_path / "service").exists()
