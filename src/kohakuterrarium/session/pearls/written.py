"""What the user did to a pearl is on the disk before they hear that it is done."""

from typing import Any

from kohakuterrarium.utils.file.computer import computer_refusal


def write_out(store: Any) -> None:
    """Have everything recorded so far in the session's file (requires blocking).

    When the computer refuses that, it is a ``ComputerRefusedError``.
    """
    try:
        store.flush()
    except Exception as error:
        raise computer_refusal(error, store.path) or error


__all__ = ["write_out"]
