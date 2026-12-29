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
    read_all,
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
    """Those of the creature in ``creature``.

    What a generation is made of is in the methods under "its files"; everything else
    goes by the names these give to the files.
    """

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

    # ── its files ────────────────────────────────────────────────

    def files(self, key: str = "") -> dict[str, Path]:
        """The files of one by their names, "" for the present ones."""
        return _files(self.folder(key) if key else self.creature)

    def place(self, name: str) -> Path:
        """Where the file with that name lies now."""
        return self.creature / name

    def state(self) -> str:
        """A mark of what the files say now; another one after every change."""
        return state_of_files(self.creature)

    def _is_blank(self) -> bool:
        """Whether nobody has written anything yet; raises :class:`InvalidConfig`."""
        _, prompts = creature_texts(self.creature)
        files = render_creature(self.creature.name, None, starter="blank")
        blank = {path: text for path, text in files.items() if path != "config.yaml"}
        return prompts == blank

    def _texts(self, key: str) -> tuple[dict[str, Any], dict[str, str]]:
        return creature_texts(self.folder(key) if key else self.creature)

    def _told_apart(self, name: str) -> bool:
        """Whether a file is part of what :meth:`_texts` says."""
        prompt = name.startswith("prompts/") and name.lower().endswith((".md", ".txt"))
        return prompt or name in ("config.yaml", "config.yml")

    # ── keeping ──────────────────────────────────────────────────

    def keep(self, by: str, why: str = "", *, unreadable: bool = False) -> str:
        """Keep the files as they are unless the newest one has them; their state.

        With a config that cannot be read there is nothing to compare with: then the
        answer is "", and only with ``unreadable`` the files are kept all the same.
        """
        if not self.creature.is_dir():
            return ""
        state, rows = self.state(), self.rows()
        if rows and rows[-1].state == state:
            return "" if rows[-1].by == UNREADABLE else state
        try:
            blank = self._is_blank()
        except InvalidConfig:
            if not unreadable:
                return ""
            by = UNREADABLE
        else:
            if not rows and blank:
                by = START
        key = f"{int(rows[-1].id) + 1 if rows else 1:04}"
        self._copy(self.home / key, self.home / rows[-1].id if rows else None)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        row = asdict(Generation(key, now, by, why.strip()[:WHY_CHARS], state))
        del row["id"]
        write_json(self.home / f"{key}.json", row)
        return "" if by == UNREADABLE else state

    def _copy(self, target: Path, earlier: Path | None) -> None:
        """Copy the files; one that did not change is the same file as in ``earlier``."""
        if target.exists():
            shutil.rmtree(target)
        target.mkdir(parents=True)
        (self.home / ".gitignore").write_text("*\n", encoding="utf-8")
        for path, source in self.files().items():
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
        config, prompts = self._texts(key)
        differ = self._differing(self.files(key), self.files())
        return {"config": config, "prompts": prompts, "files": differ}

    def changed(self, key: str, since: str | None = None) -> dict[str, Any]:
        """What is different in ``key`` from ``since``; "" is the present state.

        Without ``since`` it is the one before it, and nothing at all before the first.
        ``before`` and ``now`` are ``{id, config, prompts}``; ``files`` as in
        :meth:`compared`.
        """
        since = self._one_before(key) if since is None else since
        before = self.files(since) if since is not None else {}
        return {
            "before": self._side(since),
            "now": self._side(key),
            "files": self._differing(before, self.files(key)),
        }

    def _side(self, key: str | None) -> dict[str, Any]:
        """The config and the prompts of one; empty for None."""
        try:
            config, prompts = self._texts(key) if key is not None else ({}, {})
        except InvalidConfig as exc:
            raise InvalidRequestError(f"The config cannot be read: {exc}") from exc
        return {"id": key, "config": config, "prompts": prompts}

    def _differing(
        self, before: dict[str, Path], now: dict[str, Path]
    ) -> dict[str, dict[str, str | None]]:
        """The text ``before`` and ``now`` of each file that is not the same in both, but
        for those that are told apart and those too large to be compared."""
        return {
            name: {"before": _text(before.get(name)), "now": _text(now.get(name))}
            for name in sorted(before.keys() | now.keys())
            if not _same(before.get(name), now.get(name))
            and not self._told_apart(name)
            and not _is_large(before.get(name), now.get(name))
        }

    def _one_before(self, key: str) -> str | None:
        rows = [one for one in self.rows() if one.by != UNREADABLE]
        if key:
            earlier = [one for one in rows if one.id < key]
        else:
            state = self.state()
            earlier = [one for one in rows if one.state != state]
        return earlier[-1].id if earlier else None

    def restore(self, key: str, paths: Iterable[str]) -> None:
        """Make files what they were in ``key``.

        One that came with the generation after it goes, unless it was written since.
        """
        before, now = self.files(key), self.files()
        after = next((one.id for one in self.rows() if one.id > key), None)
        made = self.files(after) if after is not None else {}
        for path in paths:
            if path in before:
                write_user_file(self.place(path), read_all(before[path]))
            elif path in now and _same(made.get(path), now[path]):
                self._remove(now[path])

    def _remove(self, file: Path) -> None:
        remove_file(file)

    def go_back(self, key: str) -> None:
        """Make the creature what it was in ``key``; its name stays, and what it is
        now is a generation too."""
        before = self.files(key)
        self.keep(HAND, unreadable=True)
        name = _name(self.creature)
        self._make(before, self.files())
        if name and name != _name(self.creature):
            save_creature_merged(self.creature / "config.yaml", {"name": name})
        self.keep(BACK, self._why(key))

    def _why(self, key: str) -> str:
        return next((one.why for one in self.rows() if one.id == key), "")

    def _make(self, before: dict[str, Path], now: dict[str, Path]) -> None:
        """Give the files ``now`` what ``before`` had; those that were not there go."""
        for path, file in now.items():
            if path not in before:
                self._remove(file)
        for path, file in before.items():
            if not _same(file, now.get(path)):
                write_user_file(self.place(path), read_all(file))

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


def _is_large(*files: Path | None) -> bool:
    return any(file.stat().st_size > LARGEST for file in files if file is not None)


def _same(one: Path | None, other: Path | None) -> bool:
    if one is None or other is None or not one.is_file() or not other.is_file():
        return False
    if one.stat().st_size != other.stat().st_size:
        return False
    return read_all(one) == read_all(other)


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
        return read_all(file, encoding="utf-8")
    except UnicodeDecodeError:
        return f"({file.stat().st_size} bytes)"


__all__ = ["BACK", "HAND", "KEEPER", "START", "Generation", "Generations"]
