"""The check of a folder: a package with all it lists, one creature, or one recipe."""

from dataclasses import dataclass, field
from pathlib import Path

from kohakuterrarium.errors import ConfigNotFoundError, PackageError
from kohakuterrarium.package_check.configs import check_creature, check_recipe
from kohakuterrarium.package_check.fault import Fault, Faults
from kohakuterrarium.package_check.manifest import FOLDERS, ManifestCheck
from kohakuterrarium.package_check.places import about_files, place_of
from kohakuterrarium.packages.as_installed import as_installed
from kohakuterrarium.packages.locations import (
    find_package_root_for_path,
    is_package_name,
)
from kohakuterrarium.packages.manifest import _load_manifest
from kohakuterrarium.packages.resolve import resolve_any_path
from kohakuterrarium.packages.walk import list_packages, manifest_entry_rel_path
from kohakuterrarium.terrarium.config import is_recipe

_MANIFEST = ("kohaku.yaml", "kohaku.yml")


@dataclass
class Checked:
    """The answer: whose it is, how many parts of each kind it has, what is wrong."""

    name: str
    parts: dict[str, int] = field(default_factory=dict)
    found: list[Fault] = field(default_factory=list)

    @property
    def faults(self) -> list[Fault]:
        """What keeps something from working."""
        return [one for one in self.found if not one.minor]

    @property
    def warnings(self) -> list[Fault]:
        return [one for one in self.found if one.minor]


def _file_in(folder: Path, names: tuple[str, ...]) -> Path | None:
    return next((folder / name for name in names if (folder / name).is_file()), None)


def is_package(target: str | Path) -> bool:
    """Whether ``target`` is the folder of a package, or its manifest."""
    path = resolve_any_path(target)
    return path.name in _MANIFEST if path.is_file() else bool(_file_in(path, _MANIFEST))


def _check_package(name: str, root: Path, faults: Faults) -> dict[str, int]:
    """Check the manifest, its parts and every creature and recipe of the package."""
    record = next(one for one in list_packages() if one["name"] == name)
    if record["problem"]:
        files, said = about_files(record["problem"])
        faults.add(*place_of(said, files or [_file_in(root, _MANIFEST) or root]), said)
        return {}
    ManifestCheck(name, root, record, faults).run(_load_manifest(root))
    for kind, check in (("creatures", check_creature), ("terrariums", check_recipe)):
        for entry in record[kind] if isinstance(record[kind], list) else ():
            path = manifest_entry_rel_path(entry, kind)
            file = _file_in(root / path, FOLDERS[kind]) if path else None
            if file is not None:
                check(file, faults)
    return {
        kind: len(entries)
        for kind, entries in record.items()
        if isinstance(entries, list) and entries and kind != "needs"
    }


def check(target: str | Path = ".") -> Checked:
    """Check a package folder, a creature or a recipe; blocking.

    ``target`` is a path or a reference such as ``@pack/creatures/name``. A package need
    not be installed. Its code is imported, as at its use; no model is asked. See
    :func:`as_installed` for why this is for a command and not for a server.

    Raises:
        ConfigNotFoundError: there is nothing of the kind at ``target``.
        PackageError: a reference to a package leads nowhere.
    """
    path = resolve_any_path(target).resolve()
    folder = path.parent if path.is_file() else path
    package = is_package(path)
    recipe = (
        path
        if path.is_file() and is_recipe(path)
        else _file_in(folder, FOLDERS["terrariums"])
    )
    config = recipe or (
        path if path.is_file() else _file_in(folder, FOLDERS["creatures"])
    )
    if not package and config is None:
        raise ConfigNotFoundError(
            f"{path} has no kohaku.yaml, config.yaml or terrarium.yaml"
        )
    root = folder if package else find_package_root_for_path(folder)
    faults = Faults()
    if root is None:
        (check_recipe if recipe else check_creature)(config, faults)
        return Checked(folder.name, found=faults.in_order())

    name = _name_of(root)
    parts: dict[str, int] = {}
    with as_installed(name, root):
        if package:
            parts = _check_package(name, root, faults)
        else:
            (check_recipe if recipe else check_creature)(config, faults)
    return Checked(name if package else folder.name, parts, faults.in_order())


def _name_of(root: Path) -> str:
    """The name under which the package in ``root`` would be installed."""
    installed = {Path(one["path"]).resolve(): one["name"] for one in list_packages()}
    if name := installed.get(root):
        return name
    try:
        name = str(_load_manifest(root).get("name") or root.name)
    except PackageError:
        name = root.name
    return name if is_package_name(name) else root.name


__all__ = ["Checked", "check", "is_package"]
