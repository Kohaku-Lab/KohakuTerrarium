"""Taking back changes of text files, or making them again, for a view of them."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.utils.file.atomic import write_atomic
from kohakuterrarium.utils.file.look import file_key
from kohakuterrarium.utils.file.text.change import CannotTakeBack, hunk_count, take_back
from kohakuterrarium.utils.file.text.encoding import Encoding, load_text


def _nothing_refused(_path: Path) -> None:
    return None


def take_all_back(
    changes: list[dict[str, Any]],
    texts: dict[str, str],
    again: bool,
    check: Callable[[Path], None] = _nothing_refused,
) -> dict[str, Any]:
    """Take back ``changes``, given oldest first, or make them ``again`` (blocking).

    ``texts`` are unsaved texts of an editor by path. The answer has the places that
    are ``done`` (``key``, ``path``, ``hunk``, ``by``), those ``refused`` and the new
    unsaved ``texts``. ``check`` raises for a path that is closed to the caller.
    """
    work = _Work(texts, check, again)
    work.run(changes)
    return {"done": work.done, "refused": work.refused, "texts": work.shown()}


def places_of(change: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The places of ``change`` that are meant, by key, as ``done`` tells them."""
    path, by = change["path"], str(change.get("by") or "")
    return {
        f"{change['id']}:{number}": {
            "key": f"{change['id']}:{number}",
            "path": path,
            "hunk": change["hunks"][number] if "hunks" in change else None,
            "by": by,
        }
        for number in _places(change)
    }


class _File:
    """The text of one file, and the unsaved one of an editor when there is one."""

    def __init__(self, path: Path, unsaved: str | None) -> None:
        self.path = path
        self.unsaved = unsaved
        self.saved: str | None = None
        self._encoding = Encoding()
        self.changed = False
        try:
            self.saved, self._encoding = load_text(path)
        except FileNotFoundError:
            pass

    def take_back(self, change: dict[str, Any], number: int, again: bool) -> None:
        saved = take_back(self.saved, change, number, again=again)
        unsaved = self.unsaved
        if unsaved is not None:
            try:
                unsaved = take_back(unsaved, change, number, again=again)
            except CannotTakeBack:
                raise CannotTakeBack("unsaved") from None
        self.saved, self.unsaved, self.changed = saved, unsaved, True

    def write(self) -> None:
        if self.saved is None:
            self.path.unlink()
        else:
            data = self._encoding.encode(self.saved)
            write_atomic(self.path, data, keep_access=self.path.exists())


class _Work:
    """One request, done on a worker thread."""

    def __init__(
        self, texts: dict[str, str], check: Callable[[Path], None], again: bool
    ) -> None:
        self._names = {name: file_key(name) for name in texts}
        self._texts = {self._names[name]: text for name, text in texts.items()}
        self._check = check
        self._again = again
        # By file, whichever way a change spells its path.
        self._files: dict[str, _File] = {}
        self.done: list[dict[str, Any]] = []
        self.refused: list[dict[str, str]] = []

    def run(self, changes: list[dict[str, Any]]) -> None:
        paths = [self._real(change) for change in changes]
        steps = [
            (change, path, number)
            for change, path in zip(changes, paths, strict=True)
            for number in _places(change)
        ]
        waiting: dict[str, list[dict[str, Any]]] = {}
        for change, path, number in steps if self._again else reversed(steps):
            key = f"{change['id']}:{number}"
            try:
                file = self._file(path)
                file.take_back(change, number, self._again)
            except CannotTakeBack as problem:
                self._refuse(key, change["path"], problem.reason)
                continue
            except OSError:
                self._refuse(key, change["path"], "denied")
                continue
            waiting.setdefault(file_key(path), []).append(places_of(change)[key])
        for name, places in waiting.items():
            try:
                self._files[name].write()
            except (OSError, UnicodeEncodeError):
                self._files[name].changed = False
                for place in places:
                    self._refuse(place["key"], place["path"], "denied")
            else:
                self.done += places

    def shown(self) -> dict[str, str | None]:
        return {
            name: self._files[key].unsaved
            for name, key in self._names.items()
            if key in self._files and self._files[key].changed
        }

    def _real(self, change: dict[str, Any]) -> Path:
        path = Path(change["path"])
        if not path.is_absolute():
            raise WorkspaceFileError("invalid", f"{path} is not a full path.")
        path = path.resolve()
        self._check(path)
        return path

    def _file(self, path: Path) -> _File:
        name = file_key(path)
        if name not in self._files:
            self._files[name] = _File(path, self._texts.get(name))
        return self._files[name]

    def _refuse(self, key: str, path: str, reason: str) -> None:
        self.refused.append({"key": key, "path": path, "reason": reason})


def _places(change: dict[str, Any]) -> list[int]:
    count = hunk_count(change) or 1
    only = change.get("only")
    return [n for n in range(count) if only is None or n in only]


__all__ = ["places_of", "take_all_back"]
