"""Why this computer could not join another KohakuTerrarium."""

from kohakuterrarium.errors import KTError


class JoinError(KTError):
    """``reason`` is a word the pages know, ``detail`` what was behind it."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(detail or reason)
        self.reason = reason
        self.detail = detail


__all__ = ["JoinError"]
