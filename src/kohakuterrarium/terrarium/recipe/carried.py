"""What a creature or a recipe is made of, gathered for another machine.

A config names others by paths of this computer. What it names goes along in the same
places to each other, and a path that only this computer knows is written anew.
"""

import os
import posixpath
import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from kohakuterrarium.core.config.files import with_files
from kohakuterrarium.core.config.load import (
    expanded,
    find_config_file,
    load_config_file,
    resolve_base_config,
)
from kohakuterrarium.errors import ConfigNotFoundError
from kohakuterrarium.laboratory.bundle import read_file, read_folder
from kohakuterrarium.packages.resolve import (
    package_ref,
    resolve_any_path,
    resolve_package_path,
)
from kohakuterrarium.terrarium.config import find_terrarium_config
from kohakuterrarium.utils.limits import require_open

# A recipe with nothing else beside it has its folder for itself.
_OF_A_RECIPE = {"system.md", "config.yaml", "config.yml"}
_YAML = (".yaml", ".yml")


@dataclass(frozen=True)
class Carried:
    """The ``files`` by their places in one folder, and where the config is in it."""

    files: dict[str, bytes]
    path: str
    # The installed packages it names, which are not in ``files``.
    packages: frozenset[str]


@dataclass
class _Gathered:
    own_package: str = ""
    files: dict[Path, bytes] = field(default_factory=dict)
    rewritten: dict[Path, bytes] = field(default_factory=dict)
    whole: set[Path] = field(default_factory=set)
    packages: set[str] = field(default_factory=set)

    def take_folder(self, folder: Path) -> None:
        """Everything in ``folder``."""
        if folder in self.whole:
            return
        require_open(folder)
        for rel, data in read_folder(folder).items():
            require_open(folder / rel)
            self.files[folder / rel] = data
        self.whole.add(folder)

    def take_file(self, file: Path) -> None:
        """``file``; a module with the ones beside it, which it may import."""
        if any(file.is_relative_to(folder) for folder in self.whole):
            return
        beside: list[Path] = []
        if file.suffix == ".py":
            beside = [one for one in file.parent.glob("*.py") if one.is_file()]
            for package in file.parent.glob("*/__init__.py"):
                self.take_folder(package.parent)
        for one in {file, *beside} - self.files.keys():
            require_open(one)
            self.files[one] = read_file(one)

    def take_config(self, file: Path, heirs: tuple[Path, ...] = ()) -> Path:
        """The config ``file``, its folder and what it builds on; where it is read then."""
        folder = file.parent
        self.take_folder(folder)
        if folder in heirs:
            return file
        data = load_config_file(file)
        return self.write(file, data, self.entry(data, folder, heirs))

    def write(self, file: Path, data: dict[str, Any], told: dict[str, Any]) -> Path:
        """``file`` with ``told`` in the place of ``data``, as YAML when it changed."""
        if told == data:
            return file
        target = file if file.suffix in _YAML else file.with_suffix(".yaml")
        text = yaml.safe_dump(told, allow_unicode=True, sort_keys=False)
        self.rewritten[target] = text.encode()
        return target

    def entry(
        self, data: dict[str, Any], folder: Path, heirs: tuple[Path, ...] = ()
    ) -> dict[str, Any]:
        """A config that is read in ``folder``, as it is written for the other machine."""

        def found(value: Any) -> Any:
            return self._file(value, folder, heirs)

        told = with_files(data, found)
        if "system_prompt_file" in told:
            told["system_prompt_file"] = found(told["system_prompt_file"])
        key = "base_config" if "base_config" in data else "config"
        if isinstance(ref := data.get(key), str) and ref:
            told[key] = self._base(ref, folder, heirs)
        return told

    def _base(self, ref: str, folder: Path, heirs: tuple[Path, ...]) -> str:
        said = _filled(ref, folder)
        if self._is_installed(said.strip("\"'")):
            return said
        path = resolve_base_config(said, folder)
        if path is None:
            if heirs:
                # Loading goes on without it here too.
                return ref
            raise ConfigNotFoundError(
                f"base_config {ref!r} could not be resolved (from {folder}). "
                "Install the missing package or fix the path."
            )
        path = path.resolve()
        named = package_ref(path) or ""
        if _package(named) != self.own_package and self._is_installed(named):
            return named
        if (file := find_config_file(path)) is None:
            self.take_folder(path)
        else:
            self.take_config(file, (*heirs, folder))
        return _link(said, path, folder)

    def _file(self, value: Any, folder: Path, heirs: tuple[Path, ...]) -> Any:
        if not isinstance(value, str) or not value:
            return value
        said = _filled(value, folder)
        if self._is_installed(said):
            return said
        if said.startswith("@"):
            path = resolve_package_path(said)
        else:
            asked = Path(said).expanduser()
            places = [Path(os.path.normpath(one / asked)) for one in (*heirs, folder)]
            path = next((one for one in places if one.is_file()), None)
            if path is None:
                # As it was written: what a variable holds may be no path at all.
                return value
            if not asked.is_absolute():
                self.take_file(path)
                return said.replace(os.sep, "/")
        self.take_file(path)
        return _link(said, path, folder)

    def _is_installed(self, ref: str) -> bool:
        """Whether ``ref`` names an installed package, which is then noted."""
        name = _package(ref)
        if name:
            self.packages.add(name)
        return bool(name)

    def carried(self, config: Path) -> Carried:
        """All of it, with ``config`` to be read there."""
        # One that is there already may be written differently for the other machine.
        found = {_place(path): data for path, data in self.files.items()}
        found |= {_place(path): data for path, data in self.rewritten.items()}
        root = posixpath.commonpath([*map(posixpath.dirname, found), _place(config)])
        files = {posixpath.relpath(place, root): data for place, data in found.items()}
        path = posixpath.relpath(_place(config), root)
        return Carried(files, "" if path == "." else path, frozenset(self.packages))


def carried_creature(config_path: str | Path) -> Carried:
    """The folder of a creature with what it builds on (blocking).

    Raises ConfigNotFoundError for a ``base_config`` that is not here, DeployError for a
    file that cannot be sent.
    """
    start = resolve_any_path(config_path).resolve()
    gathered = _Gathered(_package(package_ref(start) or ""))
    file = start if start.is_file() else find_config_file(start)
    if file is None:
        gathered.take_folder(start)
        return gathered.carried(start)
    file = gathered.take_config(file)
    return gathered.carried(file if start.is_file() else start)


def carried_recipe(recipe_path: str | Path) -> Carried:
    """A recipe with its creatures and the files they name; errors as above (blocking).

    Its own folder goes along where it holds nothing else.
    """
    start = resolve_any_path(recipe_path).resolve()
    file = find_terrarium_config(start)
    folder = file.parent
    gathered = _Gathered(_package(package_ref(file) or ""))
    names = {one.name for one in folder.iterdir() if one.is_file()}
    if start.is_dir() or names <= {file.name, *_OF_A_RECIPE}:
        gathered.take_folder(folder)
    else:
        gathered.take_file(file)
    data = load_config_file(file)
    inner = data.get("terrarium", data)
    if not isinstance(inner, dict):
        return gathered.carried(file)
    told = dict(inner)
    if isinstance(told.get("creatures"), list):
        told["creatures"] = [
            gathered.entry(one, folder) if isinstance(one, dict) else one
            for one in told["creatures"]
        ]
    if isinstance(told.get("root"), dict):
        told["root"] = gathered.entry(told["root"], folder)
    whole = {**data, "terrarium": told} if "terrarium" in data else told
    return gathered.carried(gathered.write(file, data, whole))


def _filled(text: str, folder: Path) -> str:
    """``text`` with the variables of this computer in it."""
    return str(expanded({"text": text}, folder)["text"])


def _package(ref: str) -> str:
    """The installed package that ``ref`` names; empty for the project of this computer."""
    return ref[1:].partition("/")[0].strip() if ref.startswith("@") else ""


def _place(path: Path) -> str:
    """Where ``path`` stands to every other one, also on another drive."""
    drive = re.sub(r"\W+", "-", path.anchor).strip("-") or "disk"
    return str(PurePosixPath("/", drive, *path.parts[1:]))


def _link(said: str, target: Path, folder: Path) -> str:
    """How a config in ``folder`` names ``target``: as it was ``said`` where that holds."""
    link = posixpath.relpath(_place(target), _place(folder))
    return said if posixpath.normpath(said) == link else link


__all__ = ["Carried", "carried_creature", "carried_recipe"]
