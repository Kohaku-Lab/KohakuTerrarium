"""Source desktop startup keeps packaged-runtime behavior opt-in."""

import json
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

from kohakuterrarium.serving.desktop import server, shell_process
from kohakuterrarium.utils import process_identity


def test_source_starts_without_built_assets_on_exact_loopback_port(
    monkeypatch, tmp_path
):
    app = SimpleNamespace(state=SimpleNamespace())
    calls = []
    monkeypatch.setattr(server, "WEB_DIST_DIR", tmp_path / "missing")
    monkeypatch.setattr(server, "create_app", lambda **kw: calls.append(kw) or app)
    monkeypatch.setattr(
        server,
        "start_uvicorn_with_port_fallback",
        lambda instance, **kw: calls.append((instance, kw))
        or (instance, kw["requested_port"]),
    )
    assert server.start_desktop_server(18001, "ERROR", source=True) == (app, 18001)
    assert calls[0]["static_dir"] is None
    assert calls[1][1]["host"] == "127.0.0.1"
    assert calls[1][1]["max_tries"] == 1
    assert app.state.desktop_source is True
    with pytest.raises(RuntimeError, match="web_dist not found"):
        server.start_desktop_server(18001, "ERROR")


def test_source_child_publishes_ready_without_refreshing_installed_commands(
    monkeypatch, tmp_path
):
    instance = SimpleNamespace(should_exit=True)
    monkeypatch.setattr(
        server, "start_desktop_server", lambda *a, source: (instance, 18001)
    )
    monkeypatch.setattr(
        server, "_refresh_shims", lambda: pytest.fail("modified installed commands")
    )
    state = tmp_path / "state.json"
    assert server.run_server_child(18001, "ERROR", state, source=True) == 0
    assert json.loads(state.read_text()) == {"status": "ready", "port": 18001}


def test_source_child_publishes_startup_failure(monkeypatch, tmp_path):
    def occupied(*args, **kwargs):
        raise RuntimeError("port in use")

    monkeypatch.setattr(server, "start_desktop_server", occupied)
    state = tmp_path / "state.json"
    assert server.run_server_child(18001, "ERROR", state, source=True) == 1
    assert json.loads(state.read_text()) == {"status": "error", "error": "port in use"}


@pytest.mark.parametrize("reused", [False, True], ids=["ended", "id reused"])
def test_the_server_stops_with_its_shell(monkeypatch, tmp_path, reused):
    """Also when another program already has the shell's process id."""
    shell = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    instance = SimpleNamespace(should_exit=False)
    monkeypatch.setattr(
        server, "start_desktop_server", lambda *a, source: (instance, 18001)
    )
    monkeypatch.setattr(shell_process, "POLL_SECONDS", 0.0)
    looks = []

    def look(pid, recorded, recorded_at):
        looks.append(process_identity.match(pid, recorded, recorded_at))
        if len(looks) == 1 and not reused:
            shell.kill()
            shell.wait()
        other = process_identity.identity(os.getpid())
        return process_identity.match(pid, other if reused else recorded, recorded_at)

    monkeypatch.setattr(shell_process, "match", look)
    try:
        state = tmp_path / "state.json"
        assert server.run_server_child(1, "ERROR", state, shell.pid, source=True) == 0
        assert instance.should_exit and looks[0] is process_identity.Match.SAME
        assert (shell.poll() is None) is reused
    finally:
        shell.kill()
        shell.wait()
