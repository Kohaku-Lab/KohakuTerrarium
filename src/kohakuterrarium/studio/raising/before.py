"""The files of a creature as the keeper found them (requires blocking).

What the keeper changed is compared with them and taken back.
"""

import base64
import hashlib
import os
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.editors.creature_files import own_files, state_of_files
from kohakuterrarium.studio.editors.workspace.fs import creature_texts
from kohakuterrarium.studio.editors.yaml.creature import InvalidConfig
from kohakuterrarium.utils.file.atomic import (
    read_json,
    remove_file,
    write_json,
    write_user_file,
)

# A larger file of a creature is neither kept nor compared.
LARGEST = 2_000_000


class Before:
    """What is kept in ``file`` of the creature in ``folder``.

    What :meth:`keep` holds counts from :meth:`take` on; until then the files as they
    were before an earlier change do.
    """

    def __init__(self, file: Path, folder: Path) -> None:
        self._file = file
        self._held = file.with_suffix(".held.json")
        self._folder = folder

    def keep(self) -> str:
        """Hold the files as they are now; the answer is their state.

        A config that cannot be read is nothing to compare with: then nothing is kept,
        and the answer is "".
        """
        try:
            creature_texts(self._folder)
        except InvalidConfig:
            self.drop()
            return ""
        state = state_of_files(self._folder)
        files = {
            path: base64.b64encode(data).decode("ascii")
            for path, data in _read(self._folder).items()
        }
        self._held.parent.mkdir(parents=True, exist_ok=True)
        write_json(self._held, {"files": files, "made": {}})
        return state

    def take(self) -> None:
        """What is held is what the files were before the last change."""
        if self._held.exists():
            os.replace(self._held, self._file)

    def let_go(self) -> None:
        """Nothing changed: what is held does not count."""
        remove_file(self._held)

    def note_made(self) -> None:
        """Note which files are new, with a mark of what they say now."""
        kept = self._kept()
        made = {
            path: _mark(data)
            for path, data in _read(self._folder).items()
            if path not in kept["files"]
        }
        if made != kept["made"]:
            write_json(self._file, {**kept, "made": made})

    def compared(self) -> dict[str, Any]:
        """``config`` and ``prompts`` as they were, and the other ``files`` that differ.

        Each of ``files`` has its text ``before`` and ``now``, None where it was not.
        """
        before, now = self._files(), _read(self._folder)
        if not before:
            raise InvalidRequestError(f"Nothing is kept of {self._folder.name}")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
            for path, data in before.items():
                target = Path(place) / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            config, prompts = creature_texts(Path(place))
        differ = {
            path: {"before": _text(before.get(path)), "now": _text(now.get(path))}
            for path in sorted(before.keys() | now.keys())
            if before.get(path) != now.get(path)
            and path not in prompts
            and not self._apart(path)
        }
        return {"config": config, "prompts": prompts, "files": differ}

    def restore(self, paths: Iterable[str]) -> None:
        """Make files what they were. One that is new goes, unless it was written since."""
        before, now, made = self._files(), _read(self._folder), self._kept()["made"]
        for path in paths:
            if path in before:
                write_user_file(self._folder / path, before[path])
            elif path in now and made.get(path) == _mark(now[path]):
                remove_file(self._folder / path)

    def drop(self) -> None:
        self.let_go()
        remove_file(self._file)

    def _kept(self) -> dict[str, dict[str, str]]:
        saved = read_json(self._file)
        found = saved if isinstance(saved, dict) else {}
        return {"files": found.get("files") or {}, "made": found.get("made") or {}}

    def _files(self) -> dict[str, bytes]:
        kept = self._kept()["files"]
        return {path: base64.b64decode(data) for path, data in kept.items()}

    def _apart(self, path: str) -> bool:
        """Whether ``path`` is the config, a prompt, or too large to be compared."""
        file = self._folder / path
        return (
            path in ("config.yaml", "config.yml")
            or (path.startswith("prompts/") and file.suffix.lower() in (".md", ".txt"))
            or (file.is_file() and file.stat().st_size > LARGEST)
        )


def _read(folder: Path) -> dict[str, bytes]:
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in own_files(folder)
        if path.stat().st_size <= LARGEST
    }


def _mark(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def _text(data: bytes | None) -> str | None:
    """What a file says; its size when that is no text."""
    if data is None:
        return None
    try:
        return data.decode("utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError:
        return f"({len(data)} bytes)"


__all__ = ["Before"]
