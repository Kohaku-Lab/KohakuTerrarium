"""The generations of a creature: its files as they were after each change.

They lie in ``.generations/`` of its folder, ``0007/`` with the files and ``0007.json``
with when, by whom and why. No creature runs from there. Everything requires blocking.
"""

import os
import shutil
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.editors.creature_files import own_files, state_of_files
from kohakuterrarium.studio.editors.creatures_crud import fork_creature, render_creature
from kohakuterrarium.studio.editors.workspace.fs import creature_texts
from kohakuterrarium.studio.editors.yaml.creature import (
    InvalidConfig,
    save_creature_merged,
)
from kohakuterrarium.utils.file.atomic import (
    read_json,
    remove_file,
    write_json,
    write_user_file,
)

FOLDER = ".generations"
# Who made a generation: the keeper, the user in the files, or the user by going back.
KEEPER, HAND, BACK = "keeper", "hand", "back"
# What is kept and not offered: the empty creature, and files that cannot be read.
START, UNREADABLE = "start", "unreadable"
WHY_CHARS = 300
# A larger file is kept and taken back, but its text is not compared.
LARGEST = 2_000_000
# How many of the messages it was tried with are remembered.
SAID = 5


@dataclass(frozen=True)
class Generation:
    """One of them; ``why`` is what the user had asked for."""

    id: str
    at: str
    by: str
    why: str
    # What :func:`state_of_files` said of the files.
    state: str

    @property
    def offered(self) -> bool:
        return self.by not in (START, UNREADABLE)


class Generations:
    """Those of the creature in ``creature``."""

    def __init__(self, creature: Path) -> None:
        self.creature = creature
        self.home = creature / FOLDER

    def rows(self) -> list[Generation]:
        """All of them, the oldest first."""
        found = [(path.stem, read_json(path)) for path in self.home.glob("[0-9]*.json")]
        return [Generation(id=key, **row) for key, row in sorted(found) if row]

    def of_state(self, state: str) -> Generation | None:
        """The newest whose files were in ``state``."""
        return next((one for one in reversed(self.rows()) if one.state == state), None)

    def told(self, key: str) -> dict[str, Any] | None:
        """One of them for a list: ``id``, ``at``, ``by``, ``why``, and whether it is ``now``."""
        rows = self.rows()
        one = next((one for one in rows if one.id == key), None)
        if one is None:
            return None
        shown = {name: getattr(one, name) for name in ("id", "at", "by", "why")}
        return {**shown, "now": one.state == rows[-1].state}

    def folder(self, key: str) -> Path:
        if not any(one.id == key for one in self.rows()):
            raise InvalidRequestError(f"There is no generation {key!r}")
        return self.home / key

    # ── keeping ──────────────────────────────────────────────────

    def keep(self, by: str, why: str = "", *, unreadable: bool = False) -> str:
        """Keep the files as they are unless the newest one has them; their state.

        With a config that cannot be read there is nothing to compare with: then the
        answer is "", and only with ``unreadable`` the files are kept all the same.
        """
        if not self.creature.is_dir():
            return ""
        state, rows = state_of_files(self.creature), self.rows()
        if rows and rows[-1].state == state:
            return "" if rows[-1].by == UNREADABLE else state
        try:
            _, prompts = creature_texts(self.creature)
        except InvalidConfig:
            if not unreadable:
                return ""
            by = UNREADABLE
        else:
            if not rows and prompts == self._blank():
                by = START
        key = f"{int(rows[-1].id) + 1 if rows else 1:04}"
        self._copy(self.home / key, self.home / rows[-1].id if rows else None)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        row = asdict(Generation(key, now, by, why.strip()[:WHY_CHARS], state))
        del row["id"]
        write_json(self.home / f"{key}.json", row)
        return "" if by == UNREADABLE else state

    def _blank(self) -> dict[str, str]:
        files = render_creature(self.creature.name, None, starter="blank")
        return {path: text for path, text in files.items() if path != "config.yaml"}

    def _copy(self, target: Path, earlier: Path | None) -> None:
        """Copy the files; one that did not change is the same file as in ``earlier``."""
        if target.exists():
            shutil.rmtree(target)
        target.mkdir(parents=True)
        (self.home / ".gitignore").write_text("*\n", encoding="utf-8")
        for path, source in _files(self.creature).items():
            place = target / path
            place.parent.mkdir(parents=True, exist_ok=True)
            was = earlier / path if earlier is not None else None
            if was is not None and _same(source, was):
                try:
                    os.link(was, place)
                    continue
                except OSError:
                    pass
            shutil.copyfile(source, place)

    # ── comparing and going back ─────────────────────────────────

    def compared(self, key: str) -> dict[str, Any]:
        """``config`` and ``prompts`` as they were, and the other ``files`` that differ.

        Each of ``files`` has its text ``before`` and ``now``, None where it was not.
        """
        folder = self.folder(key)
        config, prompts = creature_texts(folder)
        differ = _differing(_files(folder), _files(self.creature))
        return {"config": config, "prompts": prompts, "files": differ}

    def changed(self, key: str, since: str | None = None) -> dict[str, Any]:
        """What is different in ``key`` from ``since``; "" is the present state.

        Without ``since`` it is the one before it, and nothing at all before the first.
        ``before`` and ``now`` are ``{id, config, prompts}``; ``files`` as in
        :meth:`compared`.
        """
        since = self._one_before(key) if since is None else since
        before = self._place(since) if since is not None else None
        now = self._place(key)
        return {
            "before": _side(since, before),
            "now": _side(key, now),
            "files": _differing(_files(before) if before else {}, _files(now)),
        }

    def _place(self, key: str) -> Path:
        return self.folder(key) if key else self.creature

    def _one_before(self, key: str) -> str | None:
        rows = [one for one in self.rows() if one.by != UNREADABLE]
        if key:
            earlier = [one for one in rows if one.id < key]
        else:
            state = state_of_files(self.creature)
            earlier = [one for one in rows if one.state != state]
        return earlier[-1].id if earlier else None

    def restore(self, key: str, paths: Iterable[str]) -> None:
        """Make files what they were in ``key``.

        One that came with the generation after it goes, unless it was written since.
        """
        before, now = _files(self.folder(key)), _files(self.creature)
        after = next((one.id for one in self.rows() if one.id > key), None)
        made = _files(self.home / after) if after is not None else {}
        for path in paths:
            if path in before:
                write_user_file(self.creature / path, before[path].read_bytes())
            elif path in now and _same(made.get(path), now[path]):
                remove_file(self.creature / path)

    def go_back(self, key: str) -> None:
        """Make the creature what it was in ``key``; its name stays, and what it is
        now is a generation too."""
        one = next((one for one in self.rows() if one.id == key), None)
        before = _files(self.folder(key))
        self.keep(HAND, unreadable=True)
        name = _name(self.creature)
        for path, file in _files(self.creature).items():
            if path not in before:
                remove_file(file)
        for path, file in before.items():
            if not _same(file, self.creature / path):
                write_user_file(self.creature / path, file.read_bytes())
        if name and name != _name(self.creature):
            save_creature_merged(self.creature / "config.yaml", {"name": name})
        self.keep(BACK, one.why if one is not None else "")

    def copy_to(self, key: str, place: Path) -> Path:
        """A creature of its own in ``place`` that is what this one was in ``key``."""
        name = self.creature.name
        if (place / name).exists():
            shutil.rmtree(place / name)
        return fork_creature(place, name, self.folder(key), lay_in=self.creature)

    # ── what it was tried with ───────────────────────────────────

    def said(self) -> list[str]:
        """The last messages it was tried with, each once, the newest last."""
        kept = read_json(self.home / "said.json")
        return [str(one) for one in kept] if isinstance(kept, list) else []

    def note_said(self, messages: Iterable[str]) -> None:
        new = list(dict.fromkeys(filter(None, map(str.strip, messages))))
        kept = [one for one in self.said() if one not in new] + new
        if kept != self.said() and self.creature.is_dir():
            self.home.mkdir(parents=True, exist_ok=True)
            write_json(self.home / "said.json", kept[-SAID:])


def _files(folder: Path) -> dict[str, Path]:
    return {path.relative_to(folder).as_posix(): path for path in own_files(folder)}


def _side(key: str | None, folder: Path | None) -> dict[str, Any]:
    """The config and the prompts of a creature as they were in ``folder``."""
    try:
        config, prompts = creature_texts(folder) if folder else ({}, {})
    except InvalidConfig as exc:
        raise InvalidRequestError(f"The config cannot be read: {exc}") from exc
    return {"id": key, "config": config, "prompts": prompts}


def _differing(
    before: dict[str, Path], now: dict[str, Path]
) -> dict[str, dict[str, str | None]]:
    """The text ``before`` and ``now`` of each file that is not the same in both."""
    return {
        path: {"before": _text(before.get(path)), "now": _text(now.get(path))}
        for path in sorted(before.keys() | now.keys())
        if not _same(before.get(path), now.get(path))
        and not _apart(path, before.get(path), now.get(path))
    }


def _apart(path: str, *files: Path | None) -> bool:
    """Whether ``path`` is the config, a prompt, or too large to be compared."""
    return (
        path in ("config.yaml", "config.yml")
        or (path.startswith("prompts/") and path.lower().endswith((".md", ".txt")))
        or any(file.stat().st_size > LARGEST for file in files if file is not None)
    )


def _same(one: Path | None, other: Path | None) -> bool:
    if one is None or other is None or not one.is_file() or not other.is_file():
        return False
    if one.stat().st_size != other.stat().st_size:
        return False
    return one.read_bytes() == other.read_bytes()


def _name(folder: Path) -> str:
    try:
        return str(creature_texts(folder)[0].get("name") or "")
    except InvalidConfig:
        return folder.name


def _text(file: Path | None) -> str | None:
    """What a file says; its size when that is no text."""
    if file is None:
        return None
    try:
        return file.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return f"({file.stat().st_size} bytes)"


__all__ = ["BACK", "HAND", "KEEPER", "Generation", "Generations"]
