"""Lightweight native desktop bootstrap with a loading shell."""

import argparse
import html
import importlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.hosting.desktop_launch import (
    LAUNCH_ENV,
    home_url,
    launch_url,
    new_launch_token,
)
from kohakuterrarium.hosting.ending import END_SECONDS
from kohakuterrarium.serving.desktop.attention import expose_desktop_attention
from kohakuterrarium.serving.desktop.callers import only_own_page
from kohakuterrarium.serving.desktop.chrome import configure_desktop_chrome
from kohakuterrarium.serving.desktop.links import AppLinks
from kohakuterrarium.serving.desktop.palette import BACKGROUND, FOREGROUND
from kohakuterrarium.serving.desktop.pictures import Pictures
from kohakuterrarium.serving.desktop.stay.closing import Closing
from kohakuterrarium.serving.desktop.stay.record import new_record
from kohakuterrarium.serving.desktop.stay.window import (
    ServerProcess,
    join_server,
    leave_server,
)
from kohakuterrarium.serving.desktop.webview_probe import (
    INSTALL_HINT,
    native_window_available,
)
from kohakuterrarium.utils.browser_page import shown_in_browser
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.atomic import remove_file
from kohakuterrarium.utils.logging import configure_utf8_stdio, get_logger
from kohakuterrarium.utils.process.interpreter import (
    is_briefcase_runtime as _is_briefcase_runtime,
)
from kohakuterrarium.utils.process.interpreter import own_module, python_command
from kohakuterrarium.utils.process.limits import lift_process_limits
from kohakuterrarium.utils.process.startup_trace import mark as mark_startup

# The first start after an install also writes Python's compiled caches.
_START_SECONDS = 180.0
_STOP_SECONDS = 5.0

logger = get_logger(__name__)
install_lines = deferred("kohakuterrarium.utils.install.trouble:install_lines")

LOADING_HTML = """<!doctype html>
<html><head><meta charset="utf-8"><style>
html,body{height:100%;margin:0;background:BACKGROUND;color:FOREGROUND;font:16px system-ui,sans-serif}
body{display:grid;place-items:center}.shell{text-align:center}.spinner{width:34px;height:34px;
margin:0 auto 18px;border:3px solid #ccc4ba;border-top-color:#6250d5;border-radius:50%;
animation:spin .8s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}
</style></head><body><div class="shell"><div class="spinner"></div>
<div>Starting KohakuTerrarium…</div></div></body></html>""".replace(
    "BACKGROUND", BACKGROUND
).replace("FOREGROUND", FOREGROUND)


class _InProcessServer:
    def __init__(self, server):
        self.server = server
        self.pid = os.getpid()

    def poll(self):
        return None if not self.server.should_exit else 0

    def terminate(self):
        self.server.should_exit = True

    def wait(self, timeout=None):
        self.server.should_exit = True
        thread = getattr(self.server, "_kt_thread", None)
        if thread is not None:
            thread.join(timeout)
        return 0

    def kill(self):
        self.server.should_exit = True


def _error_html(message: str) -> str:
    escaped = html.escape(message)
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
html,body{{height:100%;margin:0;background:{BACKGROUND};color:{FOREGROUND};font:16px system-ui,sans-serif}}
body{{display:grid;place-items:center}}.shell{{max-width:640px;padding:32px}}h2{{color:#b42318}}
pre{{white-space:pre-wrap;color:{FOREGROUND}}}</style></head><body><div class="shell">
<h2>Startup failed</h2><pre>{escaped}</pre></div></body></html>"""


def _load_webview():
    try:
        import webview
    except ImportError:
        print("pywebview is required for 'kt app'.")
        print("Install: pip install 'KohakuTerrarium[desktop]'")
        raise SystemExit(1) from None
    return webview


WEBVIEW_SETTINGS = {
    "ALLOW_DOWNLOADS": True,
    "OPEN_EXTERNAL_LINKS_IN_BROWSER": True,
}


def configure_webview_settings(webview) -> None:
    """Let pages save files (artifacts, exports) and hand external links to the OS."""
    settings = getattr(webview, "settings", None)
    if isinstance(settings, dict):
        settings.update(WEBVIEW_SETTINGS)


def _set_windows_app_id() -> None:
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "KohakuLab.KohakuTerrarium"
        )
    except Exception:
        pass


def _set_icon_windows(icon_path: Path) -> None:
    try:
        import ctypes

        if not icon_path.exists():
            return
        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, "KohakuTerrarium")
        if not hwnd:
            return
        # WM_SETICON takes a small icon (title bar) and a large one (taskbar).
        for kind, metric in ((0, 49), (1, 11)):
            side = user32.GetSystemMetrics(metric)
            hicon = user32.LoadImageW(None, str(icon_path), 1, side, side, 0x00000010)
            if hicon:
                user32.SendMessageW(hwnd, 0x0080, kind, hicon)
    except Exception:
        pass


def _set_icon_macos(icon_path: Path) -> None:
    try:
        if not icon_path.exists():
            return
        from AppKit import NSApp, NSApplication, NSImage
        from PyObjCTools import AppHelper

        def apply_icon():
            app = NSApp() or NSApplication.sharedApplication()
            image = NSImage.alloc().initWithContentsOfFile_(str(icon_path))
            if image:
                app.setApplicationIconImage_(image)

        AppHelper.callAfter(apply_icon)
    except Exception:
        pass


def _open_in_browser(port: int, log_level: str, terminal: Any = None) -> None:
    """Serve the app and open it in the default browser (no native webview)."""
    print(INSTALL_HINT, file=sys.stderr)
    threading.Timer(2.0, shown_in_browser, args=(home_url(port),)).start()
    web = importlib.import_module("kohakuterrarium.serving.web")
    web.run_web_server(
        host="127.0.0.1",
        port=port,
        dev=False,
        log_level=log_level,
        terminal=terminal,
    )


def launch_desktop_app(port: int = 8001, log_level: str = "INFO", terminal: Any = None):
    """Detach a lightweight desktop UI process from a regular interpreter.

    ``terminal`` is told of the server that stands in for the window where none opens
    (``serving.web.Terminal``).
    """
    if not native_window_available():
        _open_in_browser(port, log_level, terminal)
        return None
    if _is_briefcase_runtime():
        run_desktop_app(port=port, log_level=log_level)
        return None
    cmd = [
        *python_command(),
        *own_module("kohakuterrarium.serving.desktop.desktop"),
        "--port",
        str(port),
        "--log-level",
        log_level,
    ]
    log_dir = config_dir()
    log_file = open(log_dir / "app.log", "w", encoding="utf-8")  # noqa: SIM115
    kwargs: dict[str, object] = {
        "stdin": subprocess.DEVNULL,
        "stdout": log_file,
        "stderr": log_file,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    else:
        kwargs["start_new_session"] = True
    child = subprocess.Popen(cmd, **kwargs)
    log_file.close()
    mark_startup(
        "desktop_child_spawned",
        surface="desktop",
        child_pid=child.pid,
        port=port,
    )
    return child


def _start_subprocess_server(
    *, port: int, log_level: str, state_path: Path, token: str = ""
):
    cmd = [
        *python_command(),
        *own_module("kohakuterrarium.serving.desktop.server"),
        "--port",
        str(port),
        "--log-level",
        log_level,
        "--state-path",
        str(state_path),
        "--parent-pid",
        str(os.getpid()),
        "--stays",
    ]
    log_file = open(config_dir() / "app.log", "a", encoding="utf-8")  # noqa: SIM115
    kwargs: dict[str, object] = {
        "stdin": subprocess.DEVNULL,
        "stdout": log_file,
        "stderr": log_file,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    else:
        kwargs["start_new_session"] = True
    if token:
        kwargs["env"] = {**os.environ, LAUNCH_ENV: token}
    child = subprocess.Popen(cmd, **kwargs)
    log_file.close()
    mark_startup(
        "desktop_server_child_spawned",
        surface="desktop",
        child_pid=child.pid,
        port=port,
    )
    return child


def _start_in_process_server(
    *, port: int, log_level: str, state_path: Path, token: str = ""
):
    from kohakuterrarium.serving.desktop.server import start_desktop_server

    if token:
        os.environ[LAUNCH_ENV] = token
    try:
        server, actual_port = start_desktop_server(port, log_level)
    finally:
        os.environ.pop(LAUNCH_ENV, None)
    state_path.write_text(
        json.dumps({"status": "ready", "port": actual_port}), encoding="utf-8"
    )
    return _InProcessServer(server)


def _start_server(*, port: int, log_level: str, state_path: Path, token: str = ""):
    if _is_briefcase_runtime():
        return _start_in_process_server(
            port=port, log_level=log_level, state_path=state_path, token=token
        )
    return _start_subprocess_server(
        port=port, log_level=log_level, state_path=state_path, token=token
    )


def _wait_for_server(child, state_path: Path, timeout: float = _START_SECONDS) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            data = json.loads(state_path.read_text(encoding="utf-8"))
            if data.get("status") in {"ready", "error"}:
                return data
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            pass
        if child.poll() is not None:
            said = "\n".join(install_lines()) or "Desktop server exited during startup."
            return {"status": "error", "error": said}
        time.sleep(0.05)
    return {"status": "error", "error": "Desktop server did not start in time."}


def _stop_server_child(child, state_path: Path | None = None) -> None:
    if child.poll() is not None:
        return
    if state_path is not None:
        try:
            state_path.write_text(json.dumps({"status": "shutdown"}), encoding="utf-8")
            child.wait(timeout=END_SECONDS)
            return
        except (OSError, TimeoutError, subprocess.TimeoutExpired):
            pass
    child.terminate()
    try:
        child.wait(timeout=_STOP_SECONDS)
    except (TimeoutError, subprocess.TimeoutExpired):
        child.kill()
        child.wait(timeout=_STOP_SECONDS)


class _OwnServer:
    """The server of this window, until the window parts from it."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._taken: tuple[ServerProcess, Path] | None = None

    def take(self, process: ServerProcess, state_path: Path) -> None:
        with self._lock:
            self._taken = (process, state_path)

    def part(self, *, quits: bool = False) -> None:
        """Leave it to a Gem that lives in it, or end it; returns when that is done."""
        with self._lock:
            taken, self._taken = self._taken, None
            if taken is not None:
                self._part_from(*taken, quits)

    @staticmethod
    def _part_from(process: ServerProcess, path: Path, quits: bool) -> None:
        try:
            can_stay = not isinstance(process, _InProcessServer)
            if can_stay and not quits and leave_server(process, path, _STOP_SECONDS):
                return
            _stop_server_child(process, path)
            remove_file(path)
        except OSError as exc:
            logger.warning("The server's record cannot be changed", error=str(exc))


def _open_server(
    own: _OwnServer, *, port: int, log_level: str, token: str
) -> tuple[dict, str]:
    """The server for this window, one that waits for a window or a new one.

    Returns what it published and the token that lets the window in.
    """
    found = None if _is_briefcase_runtime() else join_server()
    if found is not None:
        process, state_path, state = found
        own.take(process, state_path)
        mark_startup("desktop_server_joined", surface="desktop", pid=process.pid)
        return state, str(state.get("token", ""))
    state_path = new_record()
    child = _start_server(
        port=port, log_level=log_level, state_path=state_path, token=token
    )
    own.take(child, state_path)
    return _wait_for_server(child, state_path), token


def _run_startup(
    window,
    *,
    port: int,
    log_level: str,
    own: _OwnServer,
    closed: threading.Event,
    token: str = "",
    links: AppLinks | None = None,
) -> None:
    try:
        if closed.is_set():
            return
        result, token = _open_server(own, port=port, log_level=log_level, token=token)
        if closed.is_set():
            own.part()
            return
        if result.get("status") == "ready":
            actual_port = int(result["port"])
            mark_startup("desktop_server_ready", surface="desktop", port=actual_port)
            if links is not None:
                links.set_home(home_url(actual_port))
            window.load_url(
                launch_url(actual_port, token) if token else home_url(actual_port)
            )
            return
        error = str(result.get("error") or "Unknown desktop startup error")
    except Exception as exc:
        error = str(exc)
    mark_startup("desktop_startup_failed", surface="desktop", error=error)
    window.load_html(_error_html(error))


def run_desktop_app(port: int = 8001, log_level: str = "INFO") -> None:
    """Show a native loading shell, then start and navigate to the local server."""
    configure_utf8_stdio(log=True)
    lift_process_limits(log=True)
    os.environ["KT_STARTUP_SURFACE"] = "desktop"
    webview = _load_webview()
    configure_webview_settings(webview)
    icons_dir = Path(__file__).parents[2] / "app_icons"
    icon_ico = icons_dir / "app.ico"
    icon_png = icons_dir / ("app-mac.png" if sys.platform == "darwin" else "app.png")
    if sys.platform == "win32":
        _set_windows_app_id()
    own = _OwnServer()
    closed = threading.Event()
    window = webview.create_window(
        "KohakuTerrarium",
        html=LOADING_HTML,
        width=1280,
        height=800,
        min_size=(800, 500),
        zoomable=True,
        text_select=True,
        confirm_close=True,
        background_color=BACKGROUND,
    )
    expose_desktop_attention(window)
    links = AppLinks(window)
    only_own_page(webview, window, links)
    links.attach()
    Pictures(window, webview).attach()
    closing = Closing(window)
    if not _is_briefcase_runtime():
        closing.attach()
    configure_desktop_chrome(window)
    mark_startup("desktop_window_created", surface="desktop", window="loading")

    def _shown():
        mark_startup("desktop_window_shown", surface="desktop", window="loading")
        if sys.platform == "win32":
            _set_icon_windows(icon_ico)
        elif sys.platform == "darwin":
            _set_icon_macos(icon_png)

    window.events.shown += _shown

    def _closed():
        closed.set()
        own.part(quits=closing.quits)

    window.events.closed += _closed
    threading.Thread(
        target=_run_startup,
        kwargs={
            "window": window,
            "port": port,
            "log_level": log_level,
            "own": own,
            "closed": closed,
            "token": new_launch_token(),
            "links": links,
        },
        daemon=True,
        name="desktop-server-startup",
    ).start()

    if sys.platform == "darwin":
        webview.start(gui="cocoa")
    elif sys.platform == "win32":
        webview.start(icon=str(icon_ico) if icon_ico.exists() else None)
    else:
        webview.start(icon=str(icon_png) if icon_png.exists() else None)
    # The window reports its end on a thread that does not outlive this one.
    _closed()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
    )
    args = parser.parse_args()
    run_desktop_app(port=args.port, log_level=args.log_level)
    return 0


if __name__ == "__main__":
    sys.exit(main())
