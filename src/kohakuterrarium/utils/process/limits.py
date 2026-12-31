"""What a process of KT asks of the system for itself when it starts."""

import signal
import threading
from typing import Any

from kohakuterrarium.utils.platform.long_path import allow_long_paths
from kohakuterrarium.utils.process.fd_limit import raise_fd_limit


def lift_process_limits(*, log: bool = False) -> None:
    """Allow this process many open files, and on Windows paths of any length.

    What it starts can be interrupted, also when this process itself ignores that.
    """
    raise_fd_limit(log=log)
    allow_long_paths()
    _let_children_be_interrupted()


def not_heard(number: int, frame: Any) -> None:
    """Ignore a signal here; unlike ``SIG_IGN`` it is not handed on to children."""


def _let_children_be_interrupted() -> None:
    """A shell has what a script starts with ``&`` ignore these, and its children too."""
    if threading.current_thread() is not threading.main_thread():
        return
    for name in ("SIGINT", "SIGQUIT"):
        number = getattr(signal, name, None)
        if number and signal.getsignal(number) is signal.SIG_IGN:
            signal.signal(number, not_heard)


__all__ = ["lift_process_limits", "not_heard"]
