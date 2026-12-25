"""Run the desktop server for a native shell inside a bundled interpreter.

The shell ships an interpreter and this launcher package only. The sidecar
prepares the versioned release tree (first install from the bundled archive, or
an update), reports progress as JSON lines on stdout, switches imports to that
tree, and runs the desktop server until the shell asks it to stop.
"""

import argparse
import importlib
import json
import os
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from kohakuterrarium.launcher import interpreter_mode
from kohakuterrarium.launcher.bootloader import prepare
from kohakuterrarium.launcher.paths import (
    package_deps_prefix,
    scheme_site_dirs,
    site_packages_dir,
)
from kohakuterrarium.launcher.trouble import words


def emit_progress(phase: str, percent: float, message: str) -> None:
    """Print one progress update for the shell to render."""
    print(
        json.dumps({"phase": phase, "percent": percent, "message": message}),
        flush=True,
    )


# Where the bar stands when a release was put in place and the server starts.
PREPARED = 85.0
# About how many modules a server has loaded when it answers.
MODULES = 2700
LAST_WORD_SECONDS = 2.0


@contextmanager
def loading_shown(state_path: Path, start: float, message: str) -> Iterator[None]:
    """Move the bar with the modules the server loads, until ``state_path`` tells of it.

    Nothing is printed after it: Python aborts when it ends while a thread prints.
    """
    ended = threading.Event()
    args = (state_path, start, message, ended)
    shows = threading.Thread(
        target=_show_loading, args=args, name="kt-loading", daemon=True
    )
    shows.start()
    try:
        yield
    finally:
        ended.set()
        # A shell that reads no more must not hold the end.
        shows.join(LAST_WORD_SECONDS)


def _show_loading(
    state_path: Path, start: float, message: str, ended: threading.Event
) -> None:
    shown = start
    while not state_path.exists() and not ended.is_set():
        loaded = min(len(sys.modules) / MODULES, 0.99)
        percent = start + (100 - start) * loaded
        if percent - shown >= 1:
            shown = percent
            emit_progress("Starting", percent, message)
        ended.wait(0.1)


def for_the_shell(said: str, reason: str | None) -> str:
    """What the shell shows: the sentence, and the technical reason as a part below it."""
    return "\n\n".join(part for part in (said, reason) if part)


def publish_error(state_path: Path, message: str) -> None:
    state_path.write_text(
        json.dumps({"status": "error", "error": message}), encoding="utf-8"
    )


def export_release_path(site_packages: Path) -> None:
    """Let child processes import the active release as this process does."""
    existing = os.environ.get("PYTHONPATH", "")
    parts = [
        str(site_packages),
        *(str(deps) for deps in scheme_site_dirs(package_deps_prefix())),
    ]
    if existing:
        parts.append(existing)
    os.environ["PYTHONPATH"] = os.pathsep.join(parts)
    os.environ["PYTHONNOUSERSITE"] = "1"
    os.environ["KT_LAUNCHER_EXEC"] = "1"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="kt-sidecar")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
    )
    parser.add_argument("--state-path", type=Path, required=True)
    parser.add_argument("--parent-pid", type=int, default=0)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    unpacked = False
    start = 0.0

    def preparing(phase: str, percent: float, message: str) -> None:
        nonlocal unpacked, start
        unpacked = unpacked or phase == "extract"
        start = PREPARED
        emit_progress(phase, percent * PREPARED / 100, message)

    result = prepare([], progress=preparing)
    if result.done or result.site_packages is None:
        message = for_the_shell(result.said, result.error)
        publish_error(args.state_path, message or "The runtime could not be prepared.")
        return result.exit_code or 1

    site = site_packages_dir(result.version_root)
    export_release_path(site)
    interpreter_mode.activate_release(str(site))
    said = words.say(words.FIRST_START) if unpacked else result.version or ""
    emit_progress("Starting", start, said)
    with loading_shown(args.state_path, start, said):
        server = importlib.import_module("kohakuterrarium.serving.desktop.server")
        return server.run_server_child(
            args.port, args.log_level, args.state_path, parent_pid=args.parent_pid
        )


if __name__ == "__main__":
    sys.exit(main())
