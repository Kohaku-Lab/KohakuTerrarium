"""Packages that ship inside a build, installed from there without a network.

A build puts them into ``bundled_packages/`` (``scripts/bundle_packages.py``); a
source checkout has none. A copy that nobody changed follows KT: a newer KT renews it, and
before KT goes back it becomes one that the older KT can read.
"""

import shutil
import uuid
import zipfile
from pathlib import Path

from kohakuterrarium.errors import PackageError
from kohakuterrarium.packages import locations
from kohakuterrarium.packages.fingerprint import fingerprint
from kohakuterrarium.packages.installed.newer import is_later
from kohakuterrarium.packages.installed.place import put, staging, take_out
from kohakuterrarium.packages.installed.record import read_record, write_record
from kohakuterrarium.packages.installed.report import Report
from kohakuterrarium.packages.locations import (
    _packages_dir,
    away_mark,
    bundled_pins,
    get_package_root,
    replaced_copy,
)
from kohakuterrarium.packages.manifest import (
    _install_python_deps,
    _load_manifest,
    _validate_package,
)
from kohakuterrarium.packages.marketplace.marketplace import (
    running_version,
    tried_with,
)
from kohakuterrarium.utils.file.atomic import move_to
from kohakuterrarium.utils.file.path import is_link
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# What the record of a copy says of where it is from.
_ORIGIN = ("source", "ref", "spec", "version", "brought")
_COMPILED = shutil.ignore_patterns("__pycache__")


def bundled(name: str) -> Path | None:
    """The archive of package ``name`` inside this build."""
    archive = locations.BUNDLE / f"{name}.zip"
    return archive if archive.is_file() else None


def ensure_bundled(name: str) -> bool:
    """Install ``name`` from this build unless it is installed.

    The install counts as one from the marketplace, so updating it works as
    usual. Returns whether the package is installed afterwards.
    """
    if get_package_root(name) is not None:
        return True
    if bundled(name) is None:
        return False
    target = _packages_dir() / name
    unpacked = target.parent / f"{name}.tmp-{uuid.uuid4().hex[:8]}"
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        _unpack(name, unpacked)
        write_record(unpacked, **_origin(name), brought=fingerprint(unpacked))
        move_to(unpacked, target)
    except (OSError, zipfile.BadZipFile) as error:
        shutil.rmtree(unpacked, ignore_errors=True)
        if get_package_root(name) is not None:
            return True
        raise PackageError(f"Could not install {name}: {error}") from error
    _install_python_deps(target)
    return True


def is_as_brought(name: str) -> bool:
    """Whether ``name`` came with a build and nobody changed or replaced it. Reads its files."""
    root = get_package_root(name)
    brought = ((read_record(root) or {}) if root else {}).get("brought")
    return bool(brought) and brought == fingerprint(root)


def renew_bundled() -> list[str]:
    """Bring the copies that came with a build, and that nobody changed, to the version of
    this one; their names. The one that is replaced is kept, for going back."""
    renewed = []
    for name, pin in bundled_pins().items():
        try:
            if not _is_due(name, pin.get("version", "")):
                continue
            _renew(name)
        except (OSError, zipfile.BadZipFile, PackageError) as error:
            logger.warning(
                "A package that came with KT stays as it was",
                package=name,
                error=str(error),
            )
            continue
        renewed.append(name)
        logger.info("Package renewed with KT", package=name, version=pin["version"])
    return renewed


def fit_bundled_to(kt: str | None) -> list[str]:
    """Before KT goes back to its older version ``kt``: a copy that came with a build, that
    nobody changed and that ``kt`` cannot read gives its place to the one before it. Without
    one that ``kt`` can read it is taken out, until a newer KT brings it again. The names.
    """
    if not kt or not is_later(running_version(), kt):
        return []
    fitted = []
    for name in bundled_pins():
        root = _own_copy(name)
        if root is None or _can_be_read(root, kt) or not is_as_brought(name):
            continue
        try:
            _go_back(name, kt)
        except (OSError, PackageError) as error:
            logger.warning(
                "A package stays that the older KT cannot read",
                package=name,
                error=str(error),
            )
            continue
        fitted.append(name)
    return fitted


def _own_copy(name: str) -> Path | None:
    """The folder of package ``name`` when it is a plain copy in KT's own folder: no link,
    and no repository with a history of its own."""
    root = _packages_dir() / name
    linked = (_packages_dir() / f"{name}{locations.LINK_SUFFIX}").exists()
    if linked or is_link(root) or (root / ".git").exists():
        return None
    return root if root.is_dir() else None


def _can_be_read(root: Path, kt: str = "") -> bool:
    return tried_with(str(_load_manifest(root).get("framework") or ""), kt)


def _is_due(name: str, version: str) -> bool:
    if bundled(name) is None:
        return False
    if away_mark(name).exists():
        if get_package_root(name) is None:
            return True
        # The user put one there meanwhile.
        away_mark(name).unlink(missing_ok=True)
    root = _own_copy(name)
    there = str((read_record(root) or {}).get("version") or "") if root else ""
    if not there or there == version:
        return False
    newer = is_later(version, there) or not _can_be_read(root)
    return newer and is_as_brought(name)


def _renew(name: str) -> None:
    root = _own_copy(name)
    with staging(name) as new:
        _unpack(name, new)
        if root is not None:
            _keep(name, root)
        came = {**_origin(name), "brought": fingerprint(new)}
        root = put(new, name, Report(), **came)
    away_mark(name).unlink(missing_ok=True)
    try:
        _install_python_deps(root)
    except PackageError as error:
        logger.warning(
            "Libraries of a renewed package are missing", package=name, error=str(error)
        )


def _keep(name: str, root: Path) -> None:
    """Put a copy of ``root`` where :func:`fit_bundled_to` finds it, for the last one there."""
    kept = replaced_copy(name)
    if kept.exists():
        shutil.rmtree(kept)
    shutil.copytree(root, kept, ignore=_COMPILED)


def _go_back(name: str, kt: str) -> None:
    kept = replaced_copy(name)
    record = read_record(kept) or {}
    if not record.get("brought") or not _can_be_read(kept, kt):
        away_mark(name).parent.mkdir(parents=True, exist_ok=True)
        away_mark(name).touch()
        take_out(name, Report())
        return
    with staging(name) as new:
        shutil.copytree(kept, new)
        put(new, name, Report(), **{key: record.get(key) for key in _ORIGIN})


def _unpack(name: str, folder: Path) -> None:
    with zipfile.ZipFile(locations.BUNDLE / f"{name}.zip") as archive:
        archive.extractall(folder)
    _validate_package(folder, name)


def _origin(name: str) -> dict[str, str | None]:
    pin = bundled_pins()[name]
    return {
        "source": pin["repository"],
        "ref": pin["commit"],
        "spec": f"@{name}",
        "version": pin["version"],
    }


__all__ = [
    "bundled",
    "ensure_bundled",
    "fit_bundled_to",
    "is_as_brought",
    "renew_bundled",
]
