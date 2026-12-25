"""What a process of KT asks of the system for itself when it starts."""

from kohakuterrarium.utils.platform.long_path import allow_long_paths
from kohakuterrarium.utils.process.fd_limit import raise_fd_limit


def lift_process_limits(*, log: bool = False) -> None:
    """Allow this process many open files, and on Windows paths of any length."""
    raise_fd_limit(log=log)
    allow_long_paths()


__all__ = ["lift_process_limits"]
