"""Why a server is no machine of this KT yet, beside the reasons of a line to a place."""

from kohakuterrarium.errors import KTError
from kohakuterrarium.machines.by_ssh.words import REASONS

# What no waiting changes: the user has to do something first.
FOR_THE_USER = frozenset(
    {
        "already",
        "asks_always",
        "disk_full",
        "kept_elsewhere",
        "key_wanted",
        "no_build",
        "no_internet",
        "not_installed",
        "not_packed",
        "not_started",
        "not_written",
    }
)


class ServerError(KTError):
    """``code`` stands for a sentence of :mod:`.words`, which ``facts`` fill in; ``detail``
    has the words of a program."""

    def __init__(self, code: str, detail: str = "", **facts: str) -> None:
        super().__init__(REASONS[code].format(**facts))
        self.code, self.detail, self.facts = code, detail, facts

    def payload(self) -> dict[str, object]:
        """The error as plain data."""
        return {
            # The page has sentences of its own for these.
            "of": "machine",
            "code": self.code,
            "message": str(self),
            "detail": self.detail,
            "do": "",
            **self.facts,
        }


class UnknownServerError(KTError, LookupError):
    """There is no server with this id."""


__all__ = ["FOR_THE_USER", "ServerError", "UnknownServerError"]
