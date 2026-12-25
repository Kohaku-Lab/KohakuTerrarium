"""``kt run|resume|attach|web|app``: the parsed arguments handed to what starts it."""

import argparse
import sys
import time
from collections.abc import Callable

from kohakuterrarium.cli.entry.already_open import (
    USUAL_PORT,
    page_open_here,
    show_page,
)
from kohakuterrarium.cli.entry.server_terminal import ServerTerminal
from kohakuterrarium.cli.kept_aside import tell_unsaved
from kohakuterrarium.cli.task.given import Task, TaskUnusable, UnreadInput, task_from
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.terrarium.engine.cli.ktui_support import ktui_unavailable
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.deferred import deferred

run_agent_cli = deferred("kohakuterrarium.cli.run:run_agent_cli")
run_and_follow = deferred("kohakuterrarium.cli.entry.follow:run_and_follow")
resume_cli = deferred("kohakuterrarium.cli.resume:resume_cli")
attach_cli = deferred("kohakuterrarium.terrarium.engine.cli.ktui_remote:attach_cli")
forget_cli = deferred("kohakuterrarium.terrarium.engine.cli.ktui_remote:forget_cli")
run_web_server = deferred("kohakuterrarium.serving.web:run_web_server")
native_window_available = deferred(
    "kohakuterrarium.serving.desktop.webview_probe:native_window_available"
)
installed_app = deferred("kohakuterrarium.cli.entry.window:installed_app")
window_missing = deferred("kohakuterrarium.cli.entry.window:window_missing")
open_cli = deferred("kohakuterrarium.cli.open_in_app:open_cli")
launch_desktop_app = deferred(
    "kohakuterrarium.serving.desktop.desktop:launch_desktop_app"
)
quit_waiting = deferred("kohakuterrarium.serving.desktop.stay.window:quit_waiting")


def _with_task(args: argparse.Namespace, start: Callable[[Task | None], int]) -> int:
    """Run ``start`` with the task of ``args``; 2 when they give none that can run."""
    try:
        task = task_from(args)
    except TaskUnusable as exc:
        print(say("Error: {error}", error=reason(exc)), file=sys.stderr)
        return 2
    except OSError as exc:
        there = "There is nothing at {path}."
        gone = isinstance(exc, FileNotFoundError)
        why = say(there, path=args.task_file) if gone else exc.strerror
        failed = say("The task cannot be read: {error}", error=why)
        print(say("Error: {error}", error=failed), file=sys.stderr)
        return 2
    unread = UnreadInput(args)
    unread.tell()
    code = run_and_follow(
        lambda: start(task),
        llm=args.llm,
        log_level=args.log_level or "INFO",
        log_stderr=args.log_stderr,
    )
    # What came while the task ran.
    unread.tell()
    return code


def run_command(args: argparse.Namespace) -> int:
    """``kt run``; ``@pkg/...`` paths are resolved where the config is loaded."""

    def start(task: Task | None) -> int:
        return run_agent_cli(
            args.agent_path,
            args.log_level,
            session=None if args.no_session else args.session,
            io_mode=args.mode,
            llm=args.llm,
            log_stderr=args.log_stderr,
            extra_creatures=list(args.add_creatures),
            extra_channels=list(args.add_channels),
            task=task,
        )

    return _with_task(args, start)


def resume_command(args: argparse.Namespace) -> int:
    """``kt resume``."""

    def start(task: Task | None) -> int:
        return resume_cli(
            args.session,
            args.pwd,
            args.log_level,
            last=args.last,
            io_mode=args.mode,
            llm=args.llm,
            log_stderr=args.log_stderr,
            missing_images=args.missing_images,
            here=args.here,
            task=task,
        )

    return _with_task(args, start)


def attach_command(args: argparse.Namespace) -> int:
    """``kt attach``: ktui on a session running in a KT server."""
    if reason := ktui_unavailable():
        print(reason, file=sys.stderr)
        return 1
    if args.forget:
        return forget_cli(args.url)
    return attach_cli(args.session, args.url, args.creature, args.mode)


def web_command(args: argparse.Namespace) -> int:
    """``kt web``: a server, or the one that runs already unless another is asked for."""
    asks_for_another = args.host or args.port is not None or args.dev
    if not asks_for_another and (url := page_open_here()):
        show_page(url)
        return 0
    since = time.time()
    run_web_server(
        host=args.host or "127.0.0.1",
        port=USUAL_PORT if args.port is None else args.port,
        dev=args.dev,
        log_level=args.log_level or "INFO",
        terminal=_terminal(args),
    )
    tell_unsaved(since)
    return 0


def _terminal(args: argparse.Namespace) -> ServerTerminal | None:
    """The terminal of a person; None where the output is a log, or a log is asked for."""
    if args.log_level or getattr(args, "dev", False) or not is_terminal(sys.stdout):
        return None
    return ServerTerminal()


def _quit_app() -> int:
    ended, left = quit_waiting()
    if left:
        print(say("KT is still open in a window; quit it there."))
        return 1
    print(say("KT has ended." if ended else "KT was not running."))
    return 0


def app_command(args: argparse.Namespace) -> int:
    """``kt app``."""
    if args.quit:
        return _quit_app()
    if installed_app():
        return open_cli([])
    # Without a system webview the page opens in the browser, which needs no pywebview.
    if native_window_available() and (reason := window_missing()):
        print(reason, file=sys.stderr)
        return 1
    launch_desktop_app(
        port=args.port, log_level=args.log_level or "INFO", terminal=_terminal(args)
    )
    return 0


__all__ = [
    "app_command",
    "attach_command",
    "resume_command",
    "run_command",
    "web_command",
]
