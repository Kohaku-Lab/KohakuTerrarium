"""What a process of KT asks of the system for itself when it starts."""

from kohakuterrarium.utils.fd_limit import raise_fd_limit
from kohakuterrarium.utils.file.long_path import allow_long_paths


def lift_process_limits(*, log: bool = False) -> None:
    """Allow this process many open files, and on Windows paths of any length."""
    raise_fd_limit(log=log)
    allow_long_paths()


__all__ = ["lift_process_limits"]
