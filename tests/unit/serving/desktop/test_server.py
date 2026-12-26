"""The process of the desktop server: what it publishes, and when it ends."""

import json
import os
import subprocess
import sys
from types import SimpleNamespace

import httpx
import pytest

from kohakuterrarium.serving.desktop import server, shell_process
from kohakuterrarium.session.run_state import is_left_alone
from kohakuterrarium.utils.process import identity as process_identity


@pytest.fixture(autouse=True)
def goes_on(monkeypatch):
    """The process of these tests is not one that ends with its server."""
    monkeypatch.setattr(server, "end_process_soon", lambda _code: None)


@pytest.fixture
def child(monkeypatch, tmp_path):
    """Run the child around a server of the test: its exit code and last word."""
    state = tmp_path / "state.json"

    def run(running, source=True, **options):
        monkeypatch.setattr(server, "start_desktop_server", running)
        code = server.run_server_child(18001, "ERROR", state, source=source, **options)
        return code, json.loads(state.read_text(encoding="utf-8"))

    run.state = state
    return run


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
        lambda instance, **kw: calls.append(kw) or (instance, kw["requested_port"]),
    )
    assert server.start_desktop_server(18001, "ERROR", source=True) == (app, 18001)
    assert (calls[1]["host"], calls[1]["max_tries"]) == ("127.0.0.1", 1)
    assert app.state.desktop_source is True
    with pytest.raises(RuntimeError, match="web_dist not found"):
        server.start_desktop_server(18001, "ERROR")


@pytest.mark.parametrize("built", [True, False], ids=["built", "not built"])
def test_a_paired_device_gets_a_page_of_a_kt_run_from_source(
    monkeypatch, tmp_path, built
):
    """The dev server's page is on this computer only; other devices ask this one."""
    if built:
        (tmp_path / "dist").mkdir()
        (tmp_path / "dist" / "index.html").write_text("<html>KT</html>")
    monkeypatch.setattr(server, "WEB_DIST_DIR", tmp_path / "dist")
    running, port = server.start_desktop_server(0, "ERROR", source=True)
    try:
        got = httpx.get(f"http://127.0.0.1:{port}/", timeout=20)
        expected = (200, "<html>KT</html>") if built else (503, "npm run build")
        assert got.status_code == expected[0] and expected[1] in got.text
    finally:
        running.should_exit = True
        server.wait_ended(running)


def test_a_child_tells_how_its_server_came_and_went(child, monkeypatch):
    changed = []
    monkeypatch.setattr(server, "refresh_installed_shims", lambda: changed.append(1))
    # The installed commands follow an update of the app, not work on the source.
    ended = SimpleNamespace(should_exit=True)
    ready = {"status": "ready", "port": 18001}
    assert child(lambda *_a, source: (ended, 18001)) == (0, ready)
    assert changed == []
    assert child(lambda *_a, source: (ended, 18001), source=False) == (0, ready)
    assert changed == [1]

    def occupied(*_args, **_kwargs):
        raise RuntimeError("port in use")

    assert child(occupied) == (1, {"status": "error", "error": "port in use"})

    dead = SimpleNamespace(is_alive=lambda: False)
    crashed = SimpleNamespace(should_exit=False, _kt_thread=dead)
    code, told = child(lambda *_a, source: (crashed, 18001))
    assert (code, told["status"]) == (1, "error")

    asked = SimpleNamespace(should_exit=False)
    last_word = json.dumps({"status": "shutdown"})
    monkeypatch.setattr(
        server.time, "sleep", lambda _seconds: child.state.write_text(last_word)
    )
    assert child(lambda *_a, source: (asked, 18001))[0] == 0 and asked.should_exit
    assert not is_left_alone()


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
        assert is_left_alone()
        assert (shell.poll() is None) is reused
    finally:
        shell.kill()
        shell.wait()
