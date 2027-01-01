"""What was typed at a creature's prompt, kept across runs for ↑ and ctrl+r.

One JSON string per line in ``history/ktui-<creature>.jsonl`` in KT's config directory. Runs
of the same creature append to the same file; reading it cuts it back to the newest entries.
Only its owner may read it (0600), where the system has such permissions.
"""

import json
import os
import re
from pathlib import Path

from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.atomic import read_all, replace_file
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

KEPT = 500
# leaving is not something to bring back with ↑
NOT_KEPT = ("/exit", "/quit", "/q")


class PromptHistory:
    """The entries of one creature's file; without a readable file, an empty history."""

    def __init__(self, creature: str, root: Path | None = None):
        name = re.sub(r"[^\w.-]+", "_", creature) or "creature"
        self.path = (root or config_dir() / "history") / f"ktui-{name}.jsonl"
        self._last: str | None = None
        self._entries: list[str] = []

    def load(self) -> list[str]:
        """The newest entries, oldest first."""
        try:
            lines = read_all(self.path, encoding="utf-8").splitlines()
        except FileNotFoundError:
            return []
        except (OSError, ValueError) as exc:
            logger.warning(
                "ktui history unreadable", path=str(self.path), error=str(exc)
            )
            return []
        entries = [e for e in map(_entry, lines) if e][-KEPT:]
        if len(lines) > 2 * KEPT:
            self._rewrite(entries)
        self._last = entries[-1] if entries else None
        self._entries = list(entries)
        return entries

    def add(self, text: str) -> None:
        """Appends what was submitted; a repeat of the last entry is not kept twice."""
        if not text.strip() or text == self._last or text.strip() in NOT_KEPT:
            return
        self._last = text
        self._entries.append(text)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8", opener=_private) as f:
                f.write(json.dumps(text, ensure_ascii=False) + "\n")
        except (OSError, ValueError) as exc:
            logger.warning(
                "ktui history not saved", path=str(self.path), error=str(exc)
            )

    def recall(self, text: str) -> list[str]:
        """The entries with ``text`` as the newest, for this run only: never written."""
        if not self._entries or self._entries[-1] != text:
            self._entries.append(text)
        return list(self._entries)

    def _rewrite(self, entries: list[str]) -> None:
        tmp = self.path.with_suffix(".tmp")
        try:
            body = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries)
            with open(tmp, "w", encoding="utf-8", opener=_private) as f:
                f.write(body)
            replace_file(tmp, self.path)
        except (OSError, ValueError) as exc:
            logger.warning("ktui history not cut", path=str(self.path), error=str(exc))


def _private(path: str, flags: int) -> int:
    """Opens a file only its owner can read, also one that exists with wider permissions."""
    fd = os.open(path, flags, 0o600)
    if os.name == "posix":
        try:
            os.fchmod(fd, 0o600)
        except OSError as exc:
            logger.debug("ktui history mode not set", path=str(path), error=str(exc))
    return fd


def _entry(line: str) -> str | None:
    try:
        value = json.loads(line)
    except ValueError:
        return None
    return value if isinstance(value, str) else None
