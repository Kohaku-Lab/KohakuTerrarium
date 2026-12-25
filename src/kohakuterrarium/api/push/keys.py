"""The key pair by which push services know this KT; every device is bound to it."""

from pathlib import Path

from kohakuterrarium.api.remote_access.shared_file import SharedFile
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

new_key = deferred("kohakuterrarium.api.push.crypt:new_key")
public_of = deferred("kohakuterrarium.api.push.crypt:public_of")


class PushKeys:
    """Made at the first use and kept in a file that only the user can read.

    Methods read and write a small file and block.
    """

    def __init__(self, path: Path) -> None:
        self._file = SharedFile(path)
        self._private = ""
        self._public = ""

    def private(self) -> str:
        if not self._private:
            with self._file.changing():
                self._private = self._read() or self._make()
        return self._private

    def public(self) -> str:
        """What a browser is given to subscribe with."""
        if not self._public:
            self._public = public_of(self.private())
        return self._public

    def _read(self) -> str:
        try:
            kept = str((self._file.news() or {}).get("private") or "")
            if kept:
                public_of(kept)
            return kept
        except ValueError as exc:
            # Devices take the new key when they open a page again.
            logger.warning("The key for notifications is damaged", error=str(exc))
            return ""

    def _make(self) -> str:
        private = new_key()
        self._file.write({"private": private})
        return private


__all__ = ["PushKeys"]
