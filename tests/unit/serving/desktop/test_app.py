"""``kt app``: one window, the server it starts or finds, and how the two part."""

import ctypes
import json
import os
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from kohakuterrarium.hosting.desktop_launch import LAUNCH_ENV, home_url, launch_url
from kohakuterrarium.serving import web
from kohakuterrarium.serving.desktop import desktop, server
from kohakuterrarium.serving.desktop.stay.record import records_folder

READY = {"status": "ready", "port": 8002}


class _Event(list):
    def __iadd__(self, handler):
        self.append(handler)
        return self

    def fire(self):
        for handler in self:
            handler()


class _Webview(ModuleType):
    """pywebview with one window, which the user closes once the start is over."""

    def __init__(self):
        super().__init__("webview")
        self.settings = {"ALLOW_DOWNLOADS": False, "OTHER": 1}
        self.page, self.urls, self.shown = {}, [], []
        self.before_closing = lambda: None
        self.patience = 10
        self.util = SimpleNamespace(js_bridge_call=lambda *_call: None)

    def create_window(self, _title, *, html, **_options):
        # The end of a former window is still being told, and is no end of this one.
        names = "before_show before_load loaded shown closing closed"
        self.events = SimpleNamespace(**{name: _Event() for name in names.split()})
        self.settled, self.parting = threading.Event(), threading.Event()
        self.at_creation = dict(self.settings)
        self.shown.append(html)
        return self

    def expose(self, *functions):
        self.page.update({function.__name__: function for function in functions})

    def load_url(self, url):
        self.urls.append(url)
        self.settled.set()

    def load_html(self, html):
        self.shown.append(html)
        self.settled.set()

    def destroy(self):
        """The user agreed to quit."""

    def start(self, **options):
        self.options = options
        self.events.shown.fire()
        assert self.settled.wait(30)
        self.before_closing()
        # pywebview tells of the end on a thread that dies with the process.
        threading.Thread(target=self.events.closed.fire, daemon=True).start()
        assert self.parting.wait(self.patience)


class _Server:
    """The process of a server that no Gem lives in."""

    pid = 42

    def __init__(self, window, command, options):
        self.window, self.command, self.options = window, command, options
        self.path = Path(command[command.index("--state-path") + 1])
        self.ended = False

    def publishes(self, state):
        self.path.write_text(json.dumps(state), encoding="utf-8")

    def poll(self):
        try:
            asked = json.loads(self.path.read_text(encoding="utf-8"))["status"]
        except (OSError, ValueError, KeyError):
            asked = ""
        if asked in ("closed", "shutdown") and not self.ended:
            self.window.settled.set()
            self.window.parting.set()
            time.sleep(0.05)
            self.ended = True
        return 0 if self.ended else None

    def wait(self, timeout=None):
        assert self.poll() == 0


@pytest.fixture
def window(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.delenv(LAUNCH_ENV, raising=False)
    monkeypatch.setattr(
        "kohakuterrarium.serving.desktop.chrome._enable_per_monitor_dpi", lambda: None
    )
    monkeypatch.setattr(desktop, "native_window_available", lambda: True)
    webview = _Webview()
    monkeypatch.setitem(sys.modules, "webview", webview)
    return webview


@pytest.fixture
def servers(monkeypatch, window):
    """The servers that were started; each does ``servers.begins`` first."""

    class Started(list):
        begins = staticmethod(lambda one: one.publishes(READY))

    started = Started()

    def popen(command, **options):
        one = _Server(window, command, options)
        started.append(one)
        started.begins(one)
        return one

    monkeypatch.setattr(desktop.subprocess, "Popen", popen)
    return started


def test_a_window_opens_the_server_it_started_and_ends_it(window, servers, tmp_path):
    tokens = []
    for _ in range(2):
        desktop.run_desktop_app(port=8001, log_level="ERROR")
        started = servers.pop()
        token = started.options["env"][LAUNCH_ENV]
        # The port it got, not the one it was asked to take.
        assert window.urls.pop() == launch_url(8002, token)
        assert token not in " ".join(started.command) and LAUNCH_ENV not in os.environ
        # The process of the window outlives its server.
        assert started.ended and list(records_folder().glob("*.json")) == []
        tokens.append(token)
    assert len(set(tokens)) == 2 and min(map(len, tokens)) >= 32
    assert (tmp_path / "app.log").exists()
    # What the page calls goes past the check of who called, at the address it has now.
    assert window.util.js_bridge_call.windows[window].home == home_url(8002)
    assert window.at_creation["ALLOW_DOWNLOADS"] and window.at_creation["OTHER"] == 1
    # What the page calls, by name (platform/desktop/hostBridge.js).
    assert set(window.page) - {"set_desktop_theme"} == {
        "get_desktop_capabilities",
        "request_desktop_attention",
        "open_external",
        "open_page_again",
        "save_picture",
        "open_picture_window",
        "set_closing_question",
        "quit_app",
    }


def test_a_failed_start_is_told_in_the_window(window, servers):
    error = '<bad & "port">'
    servers.begins = lambda one: one.publishes({"status": "error", "error": error})
    desktop.run_desktop_app()
    assert window.urls == [] and servers[0].ended
    assert "&lt;bad &amp; &quot;port&quot;&gt;" in window.shown[-1]


@pytest.mark.parametrize("dies", [False, True])
def test_a_slow_server_is_waited_for_while_it_lives(window, servers, monkeypatch, dies):
    clock = [0.0]

    def sleep(_seconds):
        clock[0] += 10
        if clock[0] == 90:
            servers[0].ended = dies
            servers[0].publishes({} if dies else READY)

    ticking = SimpleNamespace(monotonic=lambda: clock[0], sleep=sleep)
    monkeypatch.setattr(desktop, "time", ticking)
    servers.begins = lambda _one: None
    if dies:
        window.before_closing = lambda: window.parting.set()
    desktop.run_desktop_app()
    assert bool(window.urls) is not dies
    assert ("exited during startup" in window.shown[-1]) is dies


def test_a_window_closed_during_the_start_leaves_no_server(window, servers):
    def begins(one):
        window.events.closed.fire()
        one.publishes(READY)

    servers.begins = begins
    desktop.run_desktop_app()
    assert window.urls == [] and servers[0].ended


@pytest.fixture
def waiting(window, monkeypatch, tmp_path):
    """A server that waits for a window, and what the window does to it at the end."""
    found = SimpleNamespace(pid=42)
    path = tmp_path / "waiting.json"
    parted = []

    def part(way):
        def do(*args):
            parted.append((way, args[:2] == (found, path)))
            window.parting.set()
            return True

        return do

    state = {"status": "ready", "port": 8005, "token": "fresh"}
    monkeypatch.setattr(desktop, "join_server", lambda: (found, path, state))
    monkeypatch.setattr(desktop, "leave_server", part("left"))
    monkeypatch.setattr(desktop, "_stop_server_child", part("ended"))
    return parted


@pytest.mark.parametrize("quits", [False, True])
def test_a_waiting_server_is_opened_with_its_token_and_left_again(
    window, servers, waiting, quits
):
    if quits:
        window.before_closing = lambda: window.page["quit_app"]()
    desktop.run_desktop_app()
    assert servers == [] and window.urls == [launch_url(8005, "fresh")]
    assert waiting == [("ended" if quits else "left", True)]


def test_windows_gets_the_icon_of_the_app(window, waiting, monkeypatch):
    calls = []
    shell32 = SimpleNamespace(SetCurrentProcessExplicitAppUserModelID=calls.append)
    user32 = SimpleNamespace(
        GetSystemMetrics={11: 48, 49: 24}.get,
        LoadImageW=lambda _module, _path, _kind, width, _height, _how: width,
        FindWindowW=lambda *_args: 91,
        SendMessageW=lambda *args: calls.append(args),
    )
    dlls = SimpleNamespace(shell32=shell32, user32=user32)
    monkeypatch.setattr(ctypes, "windll", dlls, raising=False)
    monkeypatch.setattr(desktop.sys, "platform", "win32")
    # An older Windows has no long paths to allow.
    old = SimpleNamespace(build=14393)
    monkeypatch.setattr(desktop.sys, "getwindowsversion", lambda: old, raising=False)
    desktop.run_desktop_app()
    # Without an id of its own the taskbar shows the icon of Python. A picture made for one
    # place and scaled for the other is blurred, so each gets the size it asks for.
    assert calls == [
        "KohakuLab.KohakuTerrarium",
        (91, 0x0080, 0, 24),
        (91, 0x0080, 1, 48),
    ]
    icon = Path(window.options["icon"])
    assert icon.suffix == ".ico" and icon.is_file()


def test_the_mac_dock_gets_the_icon_of_the_app(window, waiting, monkeypatch):
    dock = []
    app = SimpleNamespace(setApplicationIconImage_=dock.append)
    image = SimpleNamespace(initWithContentsOfFile_=lambda path: path)
    appkit = SimpleNamespace(
        NSApp=lambda: app,
        NSApplication=None,
        NSImage=SimpleNamespace(alloc=lambda: image),
    )
    tools = SimpleNamespace(AppHelper=SimpleNamespace(callAfter=lambda act: act()))
    monkeypatch.setitem(sys.modules, "AppKit", appkit)
    monkeypatch.setitem(sys.modules, "PyObjCTools", tools)
    monkeypatch.setattr(desktop.sys, "platform", "darwin")
    desktop.run_desktop_app()
    assert window.options == {"gui": "cocoa"}
    # With the margins of the icons beside it in the Dock.
    assert [Path(path).name for path in dock] == ["app-mac.png"]
    assert Path(dock[0]).is_file()


@pytest.mark.parametrize("fails", [False, True])
def test_the_launcher_app_serves_in_its_own_process(window, monkeypatch, fails):
    joined, seen = [], []

    def join(timeout):
        joined.append(timeout)
        window.parting.set()

    thread = SimpleNamespace(join=join)
    running = SimpleNamespace(should_exit=False, _kt_thread=thread)

    def start(_port, _log_level):
        seen.append(os.environ[LAUNCH_ENV])
        if fails:
            window.before_closing = lambda: window.parting.set()
            raise RuntimeError("bind failed")
        return running, 8002

    monkeypatch.setenv("KT_LAUNCHER_EXEC", "1")
    # Nothing can go on without this process, so the end waits for no answer.
    window.patience = 3
    monkeypatch.setattr(server, "start_desktop_server", start)
    monkeypatch.setattr(desktop.subprocess, "Popen", lambda *_a, **_k: pytest.fail())
    desktop.launch_desktop_app()
    # No program the creatures start later finds the token.
    assert LAUNCH_ENV not in os.environ
    assert window.urls == ([] if fails else [launch_url(8002, seen[0])])
    assert ("bind failed" in window.shown[-1]) is fails
    assert running.should_exit is bool(joined) is not fails


def test_a_terminal_gets_its_prompt_back(window, monkeypatch, tmp_path):
    calls = []
    child = SimpleNamespace(pid=73)
    monkeypatch.setattr(
        desktop.subprocess,
        "Popen",
        lambda *args, **kw: calls.append((*args, kw)) or child,
    )
    assert desktop.launch_desktop_app(port=8123, log_level="ERROR") is child
    ((command, options),) = calls
    assert command[-6:] == [
        *("-m", "kohakuterrarium.serving.desktop.desktop"),
        *("--port", "8123", "--log-level", "ERROR"),
    ]
    assert options["stdin"] == subprocess.DEVNULL
    assert options["stdout"].name == str(tmp_path / "app.log")


def test_without_a_native_window_the_app_opens_in_the_browser(monkeypatch, capsys):
    served, opened = [], []

    def timer(_delay, function, args=()):
        return SimpleNamespace(start=lambda: function(*args))

    monkeypatch.setattr(desktop, "native_window_available", lambda: False)
    monkeypatch.setattr(desktop.threading, "Timer", timer)
    monkeypatch.setattr(webbrowser, "open", opened.append)
    monkeypatch.setattr(web, "run_web_server", lambda **options: served.append(options))
    assert desktop.launch_desktop_app(port=8123, log_level="ERROR") is None
    assert [(one["host"], one["port"], one["dev"]) for one in served] == [
        ("127.0.0.1", 8123, False)
    ]
    assert opened == ["http://127.0.0.1:8123/"]
    assert "No native webview backend" in capsys.readouterr().err
