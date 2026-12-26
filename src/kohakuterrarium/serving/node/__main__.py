"""Entry of the node process: take the order, then run until the host is gone."""

import asyncio
import os
import signal
import sys
import threading
from collections.abc import Callable

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.builtins.plugin_catalog import import_plugins
from kohakuterrarium.builtins.tool_catalog import list_builtin_tools
from kohakuterrarium.builtins.user_commands import list_builtin_user_commands
from kohakuterrarium.hosting.interpreter import (
    end_loading,
    tune_server_interpreter,
)
from kohakuterrarium.launcher.outside.trust import trust_as_the_system_does
from kohakuterrarium.machines.node.apart.order import END, NodeOrder
from kohakuterrarium.machines.node.apart.process import VENV_LAUNCHER
from kohakuterrarium.serving.node.run import run_node
from kohakuterrarium.utils.config_dir import speaks_from
from kohakuterrarium.utils.logging import (
    configure_utf8_stdio,
    enable_file_logging,
    enable_stderr_logging,
    get_logger,
    print_without_room,
    set_level,
)
from kohakuterrarium.utils.process.limits import lift_process_limits
from kohakuterrarium.utils.process.name import set_process_name
from kohakuterrarium.utils.switches import LOG_STDERR

logger = get_logger(__name__)

# How long closing the sessions may take once the host is gone.
CLOSE_SECONDS = 30.0


def _take_order() -> tuple[NodeOrder, int] | None:
    """The order, and the pipe whose end tells that the host is gone.

    None when the host ended without an order. Programs that creatures start get an
    empty stdin instead of the pipe.
    """
    line = sys.stdin.buffer.readline()
    if not line:
        return None
    order = NodeOrder.from_line(line)
    pipe = os.dup(0)
    empty = os.open(os.devnull, os.O_RDONLY)
    os.dup2(empty, 0)
    os.close(empty)
    return order, pipe


def _watch_host(pipe: int, gone: Callable[[], None]) -> None:
    said = b""
    try:
        while part := os.read(pipe, 1024):
            said += part
    except OSError:
        pass
    if END not in said:
        logger.warning("the server is gone without a word")
        run_state.leave_alone()
    gone()
    # Nobody is left to end a process that does not close its sessions.
    last = threading.Timer(CLOSE_SECONDS, os._exit, args=(1,))
    last.daemon = True
    last.start()


async def _run(order: NodeOrder, pipe: int) -> None:
    ends = asyncio.Event()
    loop = asyncio.get_running_loop()

    def end(*_: object) -> None:
        try:
            loop.call_soon_threadsafe(ends.set)
        except RuntimeError:
            pass

    threading.Thread(target=_watch_host, args=(pipe, end), daemon=True).start()
    await run_node(order, ends)


def main() -> int:
    # Its first session needs them, and the host is still at its own start.
    import_plugins()
    list_builtin_tools()
    list_builtin_user_commands()
    end_loading()
    # It would send programs that creatures start to the environment of this one.
    os.environ.pop(VENV_LAUNCHER, None)
    # Ctrl+C, a closed terminal and a stopped service reach every process of the server.
    # The host decides what they mean, and its end of the pipe tells.
    for name in ("SIGINT", "SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: None)
    if (taken := _take_order()) is None:
        return 0
    order, pipe = taken
    run_state.BOOT_ID = order.boot_id
    run_state.SERVER_KEY = order.server_key
    speaks_from("server")
    set_process_name(order.process_name)
    # Before the first line of the log, which begins a file of its own otherwise.
    enable_file_logging(order.log_name)
    configure_utf8_stdio(log=True)
    print_without_room()
    set_level(order.log_level)
    if LOG_STDERR.read(False):
        enable_stderr_logging(order.log_level)
    lift_process_limits(log=True)
    trust_as_the_system_does()
    tune_server_interpreter()
    logger.info("node process starts", why=order.why, session_dir=order.session_dir)
    try:
        asyncio.run(_run(order, pipe))
    except Exception:
        logger.exception("the node process failed")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
