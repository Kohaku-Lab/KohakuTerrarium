import json
import ctypes
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.serving.desktop import desktop, shell_process
from kohakuterrarium.serving.desktop.palette import BACKGROUND, FOREGROUND
from kohakuterrarium.utils.desktop_launch import LAUNCH_ENV, launch_url
from kohakuterrarium.utils.process_identity import Match

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "src"


@pytest.fixture(autouse=True)
def _isolate_native_dpi(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "kt"))
    monkeypatch.setattr(
        "kohakuterrarium.serving.desktop.chrome._enable_per_monitor_dpi", lambda: None
    )
    monkeypatch.setattr(desktop, "native_window_available", lambda: True)


def test_webview_settings_allow_downloads_and_external_links():
    webview = SimpleNamespace(settings={"ALLOW_DOWNLOADS": False, "OTHER": 1})

    desktop.configure_webview_settings(webview)

    assert webview.settings == {
        "ALLOW_DOWNLOADS": True,
        "OPEN_EXTERNAL_LINKS_IN_BROWSER": True,
        "OTHER": 1,
    }


def test_webview_without_a_settings_table_is_left_alone():
    desktop.configure_webview_settings(SimpleNamespace())


def test_the_window_is_configured_before_it_is_created(monkeypatch):
    seen = []
    webview = _Webview([])
    webview.settings = {}
    original = webview.create_window
    webview.create_window = lambda *a, **k: (
        seen.append(dict(webview.settings)) or original(*a, **k)
    )
    monkeypatch.setattr(desktop, "configure_utf8_stdio", lambda **_k: None)
    monkeypatch.setattr(desktop.threading, "Thread", _ImmediateThread)
    monkeypatch.setattr(desktop, "_load_webview", lambda: webview)
    monkeypatch.setattr(desktop, "_start_server", lambda **_k: SimpleNamespace(pid=1))
    monkeypatch.setattr(
        desktop, "_wait_for_server", lambda *_a, **_k: {"status": "error", "error": "x"}
    )
    monkeypatch.setattr(desktop, "_stop_server_child", lambda *_a, **_k: None)

    desktop.run_desktop_app(port=8001, log_level="ERROR")

    assert seen and seen[0]["ALLOW_DOWNLOADS"] is True


def test_a_server_that_starts_slowly_is_waited_for_while_it_lives(
    tmp_path, monkeypatch
):
    state, clock = tmp_path / "state.json", [0.0]
    ended = []

    def sleep(_seconds):
        clock[0] += 10
        if clock[0] == 90:
            state.write_text('{"status": "ready", "port": 5}', encoding="utf-8")

    monkeypatch.setattr(
        desktop, "time", SimpleNamespace(monotonic=lambda: clock[0], sleep=sleep)
    )
    child = SimpleNamespace(poll=lambda: 1 if ended else None)
    assert desktop._wait_for_server(child, state)["port"] == 5
    state.write_text("{}", encoding="utf-8")
    ended.append(True)
    assert "exited" in desktop._wait_for_server(child, state)["error"]


def test_without_a_native_backend_the_app_opens_in_the_browser(monkeypatch, capsys):
    served = []
    timers = []
    monkeypatch.setattr(desktop, "native_window_available", lambda: False)
    monkeypatch.setattr(
        desktop.subprocess,
        "Popen",
        lambda *a, **k: pytest.fail("a window process was started"),
    )

    class _Timer:
        def __init__(self, delay, function, args=()):
            timers.append((delay, function, args))

        def start(self):
            pass

    monkeypatch.setattr(desktop.threading, "Timer", _Timer)
    monkeypatch.setattr(
        desktop.importlib,
        "import_module",
        lambda name: type(
            "Web",
            (),
            {"run_web_server": staticmethod(lambda **kw: served.append((name, kw)))},
        ),
    )

    assert desktop.launch_desktop_app(port=8123, log_level="ERROR") is None

    assert served == [
        (
            "kohakuterrarium.serving.web",
            {"host": "127.0.0.1", "port": 8123, "dev": False, "log_level": "ERROR"},
        )
    ]
    assert timers == [(2.0, desktop.webbrowser.open, ("http://127.0.0.1:8123/",))]
    assert "No native webview backend" in capsys.readouterr().err


class _Events:
    def __init__(self):
        self.before_show = _Event()
        self.before_load = _Event()
        self.loaded = _Event()
        self.shown = _Event()
        self.closing = _Event()
        self.closed = _Event()


class _Event:
    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self

    def fire(self):
        for handler in self.handlers:
            handler()


class _ImmediateThread:
    def __init__(self, *, target, kwargs, **_ignored):
        self.target = target
        self.kwargs = kwargs

    def start(self):
        self.target(**self.kwargs)


class _Window:
    def __init__(self):
        self.events = _Events()
        self.loaded = []
        self.html = []
        self.exposed = []

    def expose(self, *functions):
        self.exposed.extend(functions)

    def load_url(self, url):
        self.loaded.append(url)

    def load_html(self, html):
        self.html.append(html)


class _Webview:
    def __init__(self, messages):
        self.messages = messages
        self.window = _Window()
        self.created = []

    def create_window(self, *args, **kwargs):
        self.created.append((args, kwargs))
        return self.window

    def start(self, func=None, args=None, **_kwargs):
        if func:
            func(*(args or ()))
        self.window.events.shown.fire()
        self.window.events.closed.fire()


def test_desktop_module_import_stays_lightweight():
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import json, sys; import kohakuterrarium.serving.desktop.desktop; "
            "print(json.dumps(sorted(sys.modules)))",
        ],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    loaded = set(json.loads(result.stdout))

    assert "kohakuterrarium.serving.web" not in loaded
    assert "kohakuterrarium.api.app" not in loaded
    assert not any(name.startswith("fastapi") for name in loaded)
    assert not any(name.startswith("uvicorn") for name in loaded)


def test_launcher_detaches_lightweight_desktop_process(monkeypatch, tmp_path):
    calls = []
    child = SimpleNamespace(pid=73)
    monkeypatch.setattr(desktop, "_is_briefcase_runtime", lambda: False)
    monkeypatch.setattr(
        desktop.subprocess,
        "Popen",
        lambda cmd, **kwargs: calls.append((cmd, kwargs)) or child,
    )
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))

    result = desktop.launch_desktop_app(port=8123, log_level="ERROR")

    assert result is child
    assert (tmp_path / "config" / "app.log").exists()
    assert calls[0][0][:3] == [
        sys.executable,
        "-m",
        "kohakuterrarium.serving.desktop.desktop",
    ]
    assert "8123" in calls[0][0]


def test_subprocess_server_log_honors_config_dir(monkeypatch, tmp_path):
    calls = []
    child = SimpleNamespace(pid=74)
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setattr(
        desktop.subprocess,
        "Popen",
        lambda cmd, **kwargs: calls.append((cmd, kwargs)) or child,
    )

    result = desktop._start_subprocess_server(
        port=8123,
        log_level="ERROR",
        state_path=tmp_path / "state.json",
    )

    assert result is child
    assert (tmp_path / "config" / "app.log").exists()


def test_briefcase_uses_in_process_server(monkeypatch):
    in_process = object()
    monkeypatch.setattr(desktop, "_is_briefcase_runtime", lambda: True)
    monkeypatch.setattr(
        desktop, "_start_in_process_server", lambda **_kwargs: in_process
    )
    monkeypatch.setattr(
        desktop,
        "_start_subprocess_server",
        lambda **_kwargs: pytest.fail("subprocess used"),
    )

    assert (
        desktop._start_server(port=8001, log_level="ERROR", state_path=Path("state"))
        is in_process
    )


def test_windows_desktop_restores_native_app_and_window_icons(monkeypatch):
    calls = []
    shell32 = SimpleNamespace(
        SetCurrentProcessExplicitAppUserModelID=lambda app_id: calls.append(
            ("app-id", app_id)
        )
    )
    user32 = SimpleNamespace(
        LoadImageW=lambda *_args: 73,
        FindWindowW=lambda *_args: 91,
        SendMessageW=lambda *args: calls.append(("window-icon", *args)),
    )
    webview = _Webview([])
    monkeypatch.setattr(desktop.sys, "platform", "win32")
    monkeypatch.setattr(
        ctypes,
        "windll",
        SimpleNamespace(shell32=shell32, user32=user32),
        raising=False,
    )
    monkeypatch.setattr(desktop, "configure_utf8_stdio", lambda **_kwargs: None)
    monkeypatch.setattr(desktop.threading, "Thread", _ImmediateThread)
    monkeypatch.setattr(desktop, "_load_webview", lambda: webview)
    monkeypatch.setattr(
        desktop, "_start_server", lambda **_kwargs: SimpleNamespace(pid=42)
    )
    monkeypatch.setattr(
        desktop,
        "_wait_for_server",
        lambda *_args, **_kwargs: {"status": "ready", "port": 8123},
    )
    monkeypatch.setattr(desktop, "_stop_server_child", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(desktop.Path, "exists", lambda _self: True)

    desktop.run_desktop_app(port=8001, log_level="ERROR")

    assert ("app-id", "KohakuLab.KohakuTerrarium") in calls
    assert ("window-icon", 91, 0x0080, 0, 73) in calls
    assert ("window-icon", 91, 0x0080, 1, 73) in calls


def test_windows_startup_passes_window_icon_to_webview(monkeypatch):
    starts = []
    shell32 = SimpleNamespace(
        SetCurrentProcessExplicitAppUserModelID=lambda app_id: None
    )
    user32 = SimpleNamespace(
        LoadImageW=lambda *_args: 73,
        FindWindowW=lambda *_args: 91,
        SendMessageW=lambda *args: None,
    )
    webview = _Webview([])

    def _record_start(*_args, **kwargs):
        starts.append(kwargs)

    webview.start = _record_start
    monkeypatch.setattr(desktop.sys, "platform", "win32")
    monkeypatch.setattr(
        ctypes,
        "windll",
        SimpleNamespace(shell32=shell32, user32=user32),
        raising=False,
    )
    monkeypatch.setattr(desktop, "configure_utf8_stdio", lambda **_kwargs: None)
    monkeypatch.setattr(desktop.threading, "Thread", _ImmediateThread)
    monkeypatch.setattr(desktop, "_load_webview", lambda: webview)
    monkeypatch.setattr(
        desktop, "_start_server", lambda **_kwargs: SimpleNamespace(pid=42)
    )
    monkeypatch.setattr(
        desktop,
        "_wait_for_server",
        lambda *_args, **_kwargs: {"status": "ready", "port": 8123},
    )
    monkeypatch.setattr(desktop, "_stop_server_child", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(desktop.Path, "exists", lambda _self: True)

    desktop.run_desktop_app(port=8001, log_level="ERROR")

    expected = Path(desktop.__file__).parents[2] / "app_icons" / "window.ico"
    assert starts and starts[0].get("icon") == str(expected)


def test_windows_startup_passes_no_icon_when_ico_missing(monkeypatch):
    starts = []
    shell32 = SimpleNamespace(
        SetCurrentProcessExplicitAppUserModelID=lambda app_id: None
    )
    user32 = SimpleNamespace(
        LoadImageW=lambda *_args: 73,
        FindWindowW=lambda *_args: 91,
        SendMessageW=lambda *args: None,
    )
    webview = _Webview([])

    def _record_start(*_args, **kwargs):
        starts.append(kwargs)

    webview.start = _record_start
    monkeypatch.setattr(desktop.sys, "platform", "win32")
    monkeypatch.setattr(
        ctypes,
        "windll",
        SimpleNamespace(shell32=shell32, user32=user32),
        raising=False,
    )
    monkeypatch.setattr(desktop, "configure_utf8_stdio", lambda **_kwargs: None)
    monkeypatch.setattr(desktop.threading, "Thread", _ImmediateThread)
    monkeypatch.setattr(desktop, "_load_webview", lambda: webview)
    monkeypatch.setattr(
        desktop, "_start_server", lambda **_kwargs: SimpleNamespace(pid=42)
    )
    monkeypatch.setattr(
        desktop,
        "_wait_for_server",
        lambda *_args, **_kwargs: {"status": "ready", "port": 8123},
    )
    monkeypatch.setattr(desktop, "_stop_server_child", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(desktop.Path, "exists", lambda _self: False)

    desktop.run_desktop_app(port=8001, log_level="ERROR")

    assert starts and starts[0] == {"icon": None}


def test_macos_desktop_restores_native_dock_icon(monkeypatch):
    applied = []
    webview = _Webview([])
    monkeypatch.setattr(desktop.sys, "platform", "darwin")
    monkeypatch.setattr(desktop, "configure_utf8_stdio", lambda **_kwargs: None)
    monkeypatch.setattr(desktop.threading, "Thread", _ImmediateThread)
    monkeypatch.setattr(desktop, "_load_webview", lambda: webview)
    monkeypatch.setattr(
        desktop, "_start_server", lambda **_kwargs: SimpleNamespace(pid=42)
    )
    monkeypatch.setattr(
        desktop,
        "_wait_for_server",
        lambda *_args, **_kwargs: {"status": "ready", "port": 8123},
    )
    monkeypatch.setattr(desktop, "_stop_server_child", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(
        desktop, "_set_icon_macos", lambda _path: applied.append("dock-icon")
    )

    desktop.run_desktop_app(port=8001, log_level="ERROR")

    assert applied == ["dock-icon"]


def test_server_start_overlaps_loading_window_startup(monkeypatch):
    order = []
    messages = [{"status": "ready", "port": 8123}]
    webview = _Webview(messages)
    webview.window.events.shown += lambda: order.append("shown")

    monkeypatch.setattr(desktop, "configure_utf8_stdio", lambda **_kwargs: None)
    monkeypatch.setattr(desktop.threading, "Thread", _ImmediateThread)
    monkeypatch.setattr(desktop, "_load_webview", lambda: webview)
    started = {}

    def _start(**kwargs):
        started.update(kwargs)
        order.append("server")
        return SimpleNamespace(pid=42)

    monkeypatch.setattr(desktop, "_start_server", _start)
    monkeypatch.setattr(
        desktop, "_wait_for_server", lambda *_args, **_kwargs: messages[0]
    )
    monkeypatch.setattr(desktop, "_stop_server_child", lambda *_args, **_kwargs: None)

    desktop.run_desktop_app(port=8001, log_level="ERROR")

    expected = [
        "get_desktop_capabilities",
        "request_desktop_attention",
        "open_external",
        "set_closing_question",
        "quit_app",
    ]
    if sys.platform == "win32":
        expected.append("set_desktop_theme")
    assert [function.__name__ for function in webview.window.exposed] == expected
    assert order[:2] == ["server", "shown"]
    assert started["token"]
    assert webview.window.loaded == [launch_url(8123, started["token"])]
    assert webview.created[0][1]["html"] == desktop.LOADING_HTML
    assert webview.created[0][1]["background_color"] == BACKGROUND


def test_startup_and_error_pages_share_caption_palette():
    for page in (desktop.LOADING_HTML, desktop._error_html('<bad & "input">')):
        assert f"background:{BACKGROUND}" in page
        assert f"color:{FOREGROUND}" in page
        assert "#151525" not in page
    assert "&lt;bad &amp; &quot;input&quot;&gt;" in desktop._error_html(
        '<bad & "input">'
    )


def test_server_fallback_port_drives_navigation(monkeypatch):
    webview = _Webview([])
    monkeypatch.setattr(desktop, "configure_utf8_stdio", lambda **_kwargs: None)
    monkeypatch.setattr(desktop.threading, "Thread", _ImmediateThread)
    monkeypatch.setattr(desktop, "_load_webview", lambda: webview)
    started = {}
    monkeypatch.setattr(
        desktop,
        "_start_server",
        lambda **kwargs: started.update(kwargs) or SimpleNamespace(pid=42),
    )
    monkeypatch.setattr(
        desktop,
        "_wait_for_server",
        lambda *_args, **_kwargs: {"status": "ready", "port": 8002},
    )
    monkeypatch.setattr(desktop, "_stop_server_child", lambda *_args, **_kwargs: None)

    desktop.run_desktop_app(port=8001, log_level="ERROR")

    assert webview.window.loaded == [launch_url(8002, started["token"])]


def test_subprocess_server_receives_the_launch_token_only_through_its_environment(
    monkeypatch, tmp_path
):
    calls = []
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.delenv(LAUNCH_ENV, raising=False)
    monkeypatch.setattr(
        desktop.subprocess,
        "Popen",
        lambda cmd, **kwargs: calls.append((cmd, kwargs)) or SimpleNamespace(pid=1),
    )

    desktop._start_subprocess_server(
        port=8123, log_level="ERROR", state_path=tmp_path / "state.json", token="tok-1"
    )

    command, kwargs = calls[0]
    assert kwargs["env"][LAUNCH_ENV] == "tok-1"
    assert "tok-1" not in " ".join(command)
    assert LAUNCH_ENV not in os.environ


def test_in_process_server_publishes_the_launch_token_for_the_app_factory(
    monkeypatch, tmp_path
):
    seen = {}

    def _start(port, log_level):
        seen["token"] = os.environ.get(LAUNCH_ENV)
        return SimpleNamespace(should_exit=False), 8123

    monkeypatch.delenv(LAUNCH_ENV, raising=False)
    monkeypatch.setattr(
        "kohakuterrarium.serving.desktop.server.start_desktop_server", _start
    )

    desktop._start_in_process_server(
        port=8001, log_level="ERROR", state_path=tmp_path / "state.json", token="tok-2"
    )

    assert seen["token"] == "tok-2"
    assert LAUNCH_ENV not in os.environ


def test_in_process_server_clears_the_launch_token_when_startup_fails(
    monkeypatch, tmp_path
):
    def _boom(port, log_level):
        raise RuntimeError("bind failed")

    monkeypatch.delenv(LAUNCH_ENV, raising=False)
    monkeypatch.setattr(
        "kohakuterrarium.serving.desktop.server.start_desktop_server", _boom
    )

    with pytest.raises(RuntimeError, match="bind failed"):
        desktop._start_in_process_server(
            port=8001,
            log_level="ERROR",
            state_path=tmp_path / "state.json",
            token="tok-3",
        )

    assert LAUNCH_ENV not in os.environ


def test_each_launch_gets_a_distinct_token(monkeypatch):
    tokens = []
    for _ in range(2):
        webview = _Webview([])
        monkeypatch.setattr(desktop, "configure_utf8_stdio", lambda **_kwargs: None)
        monkeypatch.setattr(desktop.threading, "Thread", _ImmediateThread)
        monkeypatch.setattr(desktop, "_load_webview", lambda webview=webview: webview)
        monkeypatch.setattr(
            desktop,
            "_start_server",
            lambda **kwargs: tokens.append(kwargs["token"]) or SimpleNamespace(pid=1),
        )
        monkeypatch.setattr(
            desktop,
            "_wait_for_server",
            lambda *_a, **_k: {"status": "ready", "port": 8002},
        )
        monkeypatch.setattr(
            desktop, "_stop_server_child", lambda *_args, **_kwargs: None
        )
        desktop.run_desktop_app(port=8001, log_level="ERROR")

    assert len(set(tokens)) == 2 and all(len(token) >= 32 for token in tokens)


def test_server_error_replaces_loading_shell(monkeypatch):
    webview = _Webview([])
    monkeypatch.setattr(desktop, "configure_utf8_stdio", lambda **_kwargs: None)
    monkeypatch.setattr(desktop.threading, "Thread", _ImmediateThread)
    monkeypatch.setattr(desktop, "_load_webview", lambda: webview)
    monkeypatch.setattr(
        desktop, "_start_server", lambda **_kwargs: SimpleNamespace(pid=42)
    )
    monkeypatch.setattr(
        desktop,
        "_wait_for_server",
        lambda *_args, **_kwargs: {"status": "error", "error": "bind failed"},
    )
    monkeypatch.setattr(desktop, "_stop_server_child", lambda *_args, **_kwargs: None)

    desktop.run_desktop_app(port=8001, log_level="ERROR")

    assert not webview.window.loaded
    assert "bind failed" in webview.window.html[-1]


def test_close_during_start_stops_late_server(monkeypatch):
    stopped = []
    webview = _Webview([])
    child = SimpleNamespace(pid=42)
    monkeypatch.setattr(desktop, "configure_utf8_stdio", lambda **_kwargs: None)
    monkeypatch.setattr(desktop.threading, "Thread", _ImmediateThread)
    monkeypatch.setattr(desktop, "_load_webview", lambda: webview)

    def start_then_close(**_kwargs):
        webview.window.events.closed.fire()
        return child

    monkeypatch.setattr(desktop, "_start_server", start_then_close)
    monkeypatch.setattr(
        desktop,
        "_wait_for_server",
        lambda *_args, **_kwargs: {"status": "ready", "port": 8123},
    )
    monkeypatch.setattr(
        desktop, "_stop_server_child", lambda value, *_args: stopped.append(value)
    )

    desktop.run_desktop_app(port=8001, log_level="ERROR")

    assert stopped
    assert all(value is child for value in stopped)
    assert not webview.window.loaded


@pytest.mark.parametrize("quits", [False, True])
def test_a_waiting_server_is_opened_with_its_token_and_left_again(
    monkeypatch, tmp_path, quits
):
    stopped, left = [], []
    webview = _Webview([])
    found = SimpleNamespace(pid=42)
    path = tmp_path / "waiting.json"
    state = {"status": "ready", "port": 8005, "token": "fresh"}
    monkeypatch.setattr(desktop, "configure_utf8_stdio", lambda **_kwargs: None)
    monkeypatch.setattr(desktop.threading, "Thread", _ImmediateThread)
    monkeypatch.setattr(desktop, "_load_webview", lambda: webview)
    monkeypatch.setattr(desktop, "join_server", lambda: (found, path, state))
    monkeypatch.setattr(
        desktop, "_start_server", lambda **_kwargs: pytest.fail("a second server")
    )
    monkeypatch.setattr(
        desktop, "leave_server", lambda *args: left.append(args[:2]) or True
    )
    monkeypatch.setattr(
        desktop, "_stop_server_child", lambda *args: stopped.append(args)
    )
    if quits:
        webview.window.destroy = lambda: None
        page = webview.window.exposed
        webview.window.events.shown += lambda: next(
            function for function in page if function.__name__ == "quit_app"
        )()

    desktop.run_desktop_app(port=8001, log_level="ERROR")

    assert webview.window.loaded == [launch_url(8005, "fresh")]
    assert (left, stopped) == (
        ([], [(found, path)]) if quits else ([(found, path)], [])
    )


def test_the_process_of_the_window_waits_until_its_server_is_parted_from(
    monkeypatch, tmp_path
):
    """pywebview tells of the end on a daemon thread, which dies with the process."""
    entered, done = threading.Event(), []

    def leave(*_args):
        entered.set()
        time.sleep(0.3)
        done.append(True)
        return True

    def close():
        threading.Thread(
            target=lambda: [handler() for handler in handlers], daemon=True
        ).start()
        assert entered.wait(5)

    webview = _Webview([])
    handlers = webview.window.events.closed.handlers
    webview.window.events.closed.fire = close
    state = {"status": "ready", "port": 8005, "token": "fresh"}
    found = (SimpleNamespace(pid=42), tmp_path / "waiting.json", state)
    monkeypatch.setattr(desktop, "configure_utf8_stdio", lambda **_kwargs: None)
    monkeypatch.setattr(desktop, "_load_webview", lambda: webview)
    monkeypatch.setattr(desktop, "join_server", lambda: found)
    monkeypatch.setattr(desktop, "leave_server", leave)
    webview.window.events.shown += lambda: _until_loaded(webview.window)

    desktop.run_desktop_app(port=8001, log_level="ERROR")

    assert done == [True]


def _until_loaded(window):
    deadline = time.monotonic() + 5
    while not window.loaded and time.monotonic() < deadline:
        time.sleep(0.01)


def test_window_close_stops_server_child(monkeypatch):
    stopped = []
    webview = _Webview([])
    monkeypatch.setattr(desktop, "configure_utf8_stdio", lambda **_kwargs: None)
    monkeypatch.setattr(desktop.threading, "Thread", _ImmediateThread)
    monkeypatch.setattr(desktop, "_load_webview", lambda: webview)
    child = SimpleNamespace(pid=42)
    monkeypatch.setattr(desktop, "_start_server", lambda **_kwargs: child)
    monkeypatch.setattr(
        desktop,
        "_wait_for_server",
        lambda *_args, **_kwargs: {"status": "ready", "port": 8123},
    )
    monkeypatch.setattr(
        desktop, "_stop_server_child", lambda value, *_args: stopped.append(value)
    )

    desktop.run_desktop_app(port=8001, log_level="ERROR")

    assert stopped == [child]


def test_server_child_publishes_ready_state(monkeypatch, tmp_path):
    from kohakuterrarium.serving.desktop import server as desktop_server

    state = tmp_path / "state.json"
    server = SimpleNamespace(should_exit=True)
    monkeypatch.setattr(
        desktop_server,
        "start_desktop_server",
        lambda _port, _level, *, source=False: (server, 8002),
    )

    assert desktop_server.run_server_child(8001, "ERROR", state) == 0
    assert json.loads(state.read_text()) == {"status": "ready", "port": 8002}


def test_server_child_publishes_startup_error(monkeypatch, tmp_path):
    from kohakuterrarium.serving.desktop import server as desktop_server

    state = tmp_path / "state.json"
    monkeypatch.setattr(
        desktop_server,
        "start_desktop_server",
        lambda _port, _level, *, source=False: (_ for _ in ()).throw(
            RuntimeError("bind failed")
        ),
    )

    assert desktop_server.run_server_child(8001, "ERROR", state) == 1
    assert json.loads(state.read_text()) == {
        "status": "error",
        "error": "bind failed",
    }


def test_in_process_server_waits_for_uvicorn_thread():
    joined = []
    thread = SimpleNamespace(join=lambda timeout: joined.append(timeout))
    server = SimpleNamespace(should_exit=False, _kt_thread=thread)

    child = desktop._InProcessServer(server)
    child.terminate()
    child.wait(timeout=3)

    assert server.should_exit is True
    assert joined == [3]


def test_server_child_reports_runtime_exit(monkeypatch, tmp_path):
    from kohakuterrarium.serving.desktop import server as desktop_server

    state = tmp_path / "state.json"
    thread = SimpleNamespace(is_alive=lambda: False)
    server = SimpleNamespace(should_exit=False, _kt_thread=thread)
    monkeypatch.setattr(
        desktop_server,
        "start_desktop_server",
        lambda _port, _level, *, source=False: (server, 8002),
    )

    assert desktop_server.run_server_child(8001, "ERROR", state) == 1
    assert json.loads(state.read_text()) == {
        "status": "error",
        "error": "Desktop server stopped unexpectedly.",
    }


def test_server_child_exits_when_ui_parent_dies(monkeypatch, tmp_path):
    from kohakuterrarium.serving.desktop import server as desktop_server

    state = tmp_path / "state.json"
    joined = []
    thread = SimpleNamespace(
        is_alive=lambda: True, join=lambda timeout: joined.append(timeout)
    )
    server = SimpleNamespace(should_exit=False, _kt_thread=thread)
    monkeypatch.setattr(
        desktop_server,
        "start_desktop_server",
        lambda _port, _level, *, source=False: (server, 8002),
    )
    monkeypatch.setattr(shell_process, "match", lambda *_args: Match.GONE)

    assert desktop_server.run_server_child(8001, "ERROR", state, parent_pid=42) == 0
    assert server.should_exit is True
    assert joined == [5]


def test_server_child_honors_shutdown_state(monkeypatch, tmp_path):
    from kohakuterrarium.serving.desktop import server as desktop_server

    state = tmp_path / "state.json"
    server = SimpleNamespace(should_exit=False)
    monkeypatch.setattr(
        desktop_server,
        "start_desktop_server",
        lambda _port, _level, *, source=False: (server, 8002),
    )

    def request_shutdown(_seconds):
        state.write_text(json.dumps({"status": "shutdown"}))

    monkeypatch.setattr(desktop_server.time, "sleep", request_shutdown)

    assert desktop_server.run_server_child(8001, "ERROR", state) == 0
    assert server.should_exit is True
