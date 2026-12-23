"""Which folders of a machine one caller may work in: the rule, and its answers.

Every place that asks, a request, a command typed into a chat or another machine,
builds its :class:`FolderScope` here. :class:`OpenFolders` is plain data, so the
machine that holds the folders can judge for a caller it does not know.
"""

import os
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict

from kohakuterrarium.packages.locations import linked_folders, packages_dir, project_dir
from kohakuterrarium.utils.config_dir import config_dir, saved_sessions_dir
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.file.scope import Access, FolderScope, Refusal


@dataclass(frozen=True)
class OpenFolders:
    """The folders open to one caller on one machine.

    ``named`` are the ones an administrator lists for the account; ``own`` belong to
    the caller and may lie inside KohakuTerrarium's data.
    """

    named: tuple[str, ...] = ()
    own: tuple[str, ...] = ()

    @classmethod
    def from_body(cls, body: Mapping[str, Any]) -> "OpenFolders":
        """The folders as they arrive from another machine."""
        return cls(
            tuple(map(str, body.get("named") or ())),
            tuple(map(str, body.get("own") or ())),
        )

    def scope(
        self,
        *,
        readable: Iterable[str | Path] = (),
        private: Iterable[str | Path] = (),
    ) -> FolderScope:
        """The scope of this machine; installed packages are open for reading."""
        return FolderScope(
            self.named,
            own=self.own,
            readable=[packages_dir(), *linked_folders(), *readable],
            private=[*_private_places(), *private],
        )

    def judge(
        self,
        paths: Sequence[str],
        *,
        access: Access = "write",
        base: str | None = None,
        readable: Iterable[str | Path] = (),
        private: Iterable[str | Path] = (),
    ) -> "Judged":
        """Judge ``paths`` of this machine; relative ones start at ``base``."""
        start = Path(base) if base else None
        scope = self.scope(readable=readable, private=private)
        return Judged(
            [scope.refusal(path, access, base=start) for path in paths],
            [str(_resolved(path, start)) for path in paths],
            [folder for folder in self.own if os.path.isdir(folder)]
            + [str(folder) for folder in scope.named if folder.is_dir()],
        )


@dataclass(frozen=True)
class Judged:
    """A refusal and the path with links followed for each path, and the open folders."""

    refusals: list[Refusal]
    paths: list[str]
    folders: list[str]

    @property
    def message(self) -> str:
        """What to tell a caller whose folder is refused."""
        return closed_message(self.folders)


class CallerPlaces(TypedDict):
    """Places of this computer for one caller: open ``own`` ones, and closed ones."""

    own: list[str]
    private: list[str]


def without_private(places: CallerPlaces | None = None) -> FolderScope:
    """Everything of this machine except KohakuTerrarium's own data."""
    places = places or CallerPlaces(own=[], private=[])
    return FolderScope(
        own=[project_dir(), config_dir() / "work", *places["own"]],
        readable=[packages_dir()],
        private=[*_private_places(), *places["private"]],
        everywhere=True,
    )


def _private_places() -> list[str | Path]:
    return [config_dir(), saved_sessions_dir()]


def _resolved(value: str | Path, base: Path | None = None) -> Path:
    """``value`` as an absolute path with links followed."""
    path = coerce_fs_path(value)
    return (base / path if base else path).resolve()


def closed_message(folders: Sequence[str], where: str = "this server") -> str:
    """What to tell a caller whose folder is not open; ``folders`` are the open ones."""
    if folders:
        choice = ", ".join(folders)
        what = f"This folder is not open to your account. Choose one of these: {choice}"
    else:
        what = f"No folder on {where} is open to your account"
    return f"{what}. An administrator can name more folders in the account list."


__all__ = ["CallerPlaces", "Judged", "OpenFolders", "closed_message", "without_private"]
