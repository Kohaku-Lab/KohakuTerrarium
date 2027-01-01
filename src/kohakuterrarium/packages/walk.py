"""Package enumeration helpers."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, contextmanager
from copy import deepcopy
from pathlib import Path
from threading import local
from typing import Any

from kohakuterrarium.errors import PackageError
from kohakuterrarium.packages.installed.needed import named_in
from kohakuterrarium.packages.locations import LINK_SUFFIX
from kohakuterrarium.packages.locations import LOCAL_PROJECT_NAME
from kohakuterrarium.packages.locations import _packages_dir
from kohakuterrarium.packages.locations import get_package_root
from kohakuterrarium.packages.locations import is_leftover
from kohakuterrarium.packages.locations import missing_links
from kohakuterrarium.packages.locations import read_link
from kohakuterrarium.packages.manifest import _load_manifest
from kohakuterrarium.utils.file.look import once
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.wording.language import other_languages

logger = get_logger(__name__)

_PACKAGE_SNAPSHOT = local()


@contextmanager
def package_snapshot(seed: list[dict] | None = None):
    """Reuse one package enumeration within a bounded construction scope.

    ``seed`` is a listing the same construction took moments earlier (see
    :func:`active_package_snapshot`); it is used instead of listing again.
    """
    if getattr(_PACKAGE_SNAPSHOT, "packages", None) is not None:
        yield
        return
    _PACKAGE_SNAPSHOT.packages = (
        seed if seed is not None else once(("packages",), _list_packages_uncached)
    )
    try:
        yield
    finally:
        del _PACKAGE_SNAPSHOT.packages


@asynccontextmanager
async def packages_known() -> AsyncIterator[None]:
    """:func:`package_snapshot` for one step of the event loop, listed in a thread."""
    seed = await asyncio.to_thread(_list_packages_uncached)
    with package_snapshot(seed):
        yield


def active_package_snapshot() -> list[dict] | None:
    """The listing of the enclosing :func:`package_snapshot`, or ``None``."""
    return getattr(_PACKAGE_SNAPSHOT, "packages", None)


def list_packages() -> list[dict]:
    """List installed packages, reusing the active build-scoped snapshot."""
    snapshot = getattr(_PACKAGE_SNAPSHOT, "packages", None)
    if snapshot is not None:
        return deepcopy(snapshot)
    return _list_packages_uncached()


def missing_packages() -> list[dict]:
    """The records of linked packages whose folder is not there: a name and that folder."""
    return [
        {**_package_record(name, Path(folder), editable=True), "missing": True}
        for name, folder in missing_links().items()
    ]


def _conventional_entries(root: Path, kind: str, marker: tuple[str, ...]) -> list[dict]:
    """Every folder under ``root/kind`` holding one of ``marker`` files, as manifest entries."""
    base = root / kind
    if not base.is_dir():
        return []
    return [
        {"name": child.name, "path": f"{kind}/{child.name}"}
        for child in sorted(base.iterdir())
        if child.is_dir() and any((child / m).exists() for m in marker)
    ]


def manifest_entry_rel_path(entry, kind: str) -> str | None:
    """Normalize supported manifest entry forms to a relative path.

    Entries may provide an explicit path, a name resolved under the conventional
    kind directory, or a bare string interpreted as either form. Malformed entries
    return ``None`` so one bad declaration cannot invalidate the entire catalog.
    """
    if isinstance(entry, dict):
        rel = entry.get("path")
        if isinstance(rel, str) and rel:
            return rel
        entry_name = entry.get("name")
        if isinstance(entry_name, str) and entry_name:
            return f"{kind}/{entry_name}"
        return None
    if isinstance(entry, str) and entry:
        return entry if "/" in entry else f"{kind}/{entry}"
    return None


def _local_project_record() -> dict | None:
    """The local project as a package record, or None until it exists."""
    root = get_package_root(LOCAL_PROJECT_NAME)
    if root is None:
        return None
    record = _package_record(LOCAL_PROJECT_NAME, root, editable=True)
    record["local"] = True
    return record


def _package_record(name: str, pkg_dir: Path, *, editable: bool) -> dict:
    """What a package has. Without a list of them in the manifest, every folder below
    ``creatures/`` and ``terrariums/`` counts."""
    problem = ""
    try:
        manifest = _load_manifest(pkg_dir)
    except PackageError as error:
        manifest, problem = {}, str(error)
        logger.warning("A package cannot be read", package=name, error=problem)
    creatures = manifest.get("creatures") or _conventional_entries(
        pkg_dir, "creatures", ("config.yaml", "config.yml")
    )
    terrariums = manifest.get("terrariums") or _conventional_entries(
        pkg_dir, "terrariums", ("terrarium.yaml", "terrarium.yml")
    )
    return {
        # Why its manifest cannot be read; what is in its folders is known all the same.
        "problem": problem,
        # The install-dir name is the identity every lookup keys on; ``manifest_name`` is display only.
        "name": name,
        "manifest_name": manifest.get("name", name),
        "version": manifest.get("version", "?"),
        "description": manifest.get("description", ""),
        "description_i18n": other_languages(manifest),
        "framework": str(manifest.get("framework") or ""),
        "path": str(pkg_dir),
        "editable": editable,
        "local": False,
        "needs": [one.name for one in named_in(manifest)],
        "creatures": creatures,
        "terrariums": terrariums,
        "tools": manifest.get("tools") or [],
        "plugins": manifest.get("plugins") or [],
        "subagents": manifest.get("subagents") or [],
        "llm_presets": manifest.get("llm_presets") or [],
        "io": manifest.get("io") or [],
        "triggers": manifest.get("triggers") or [],
        "skills": manifest.get("skills") or [],
        "commands": manifest.get("commands") or [],
        "user_commands": manifest.get("user_commands") or [],
        "prompts": manifest.get("prompts") or [],
        "templates": manifest.get("templates") or [],
        "drive_registrations": manifest.get("drive_registrations") or [],
        "llm_backends": manifest.get("llm_backends") or [],
        "chat_apps": manifest.get("chat_apps") or [],
        "voice_services": manifest.get("voice_services") or [],
        "stickers": manifest.get("stickers") or [],
        "ui": manifest.get("ui") or {},
    }


def _manifest_mtime(root: Path | None) -> int:
    if root is None:
        return 0
    for name in ("kohaku.yaml", "kohaku.yml"):
        try:
            return (root / name).stat().st_mtime_ns
        except OSError:
            continue
    return 0


def packages_fingerprint() -> tuple:
    """Cheap identity of the installed-package set, for caches built from it.

    Changes when a package is installed, removed, or its manifest is edited.
    Uses ``stat`` only; no manifest is parsed.
    """
    return once("installed packages", _fingerprint)


def _fingerprint() -> tuple:
    root = _packages_dir()
    entries: list[tuple] = [(str(root),)]
    if root.is_dir():
        for entry in sorted(root.iterdir()):
            if entry.suffix == LINK_SUFFIX:
                target = read_link(entry.stem)
                entries.append((entry.name, _manifest_mtime(target), str(target)))
            elif entry.is_dir():
                entries.append((entry.name, _manifest_mtime(entry)))
    entries.append(("", _manifest_mtime(get_package_root(LOCAL_PROJECT_NAME))))
    return tuple(entries)


def _list_packages_uncached() -> list[dict]:
    """List installed packages, then the local project when it exists."""
    results = _list_installed()
    local = _local_project_record()
    if local is not None:
        results.append(local)
    return results


def _list_installed() -> list[dict]:
    """List all installed packages with their creatures and terrariums."""
    # Honour test monkeypatches against ``locations.PACKAGES_DIR`` by
    # consulting ``_packages_dir()`` rather than the captured constant.
    packages_dir = _packages_dir()
    if not packages_dir.exists():
        return []

    seen: set[str] = set()
    results = []

    for entry in sorted(packages_dir.iterdir()):
        # Determine package name from either dir or .link file
        if entry.suffix == LINK_SUFFIX:
            name = entry.stem
            link_target = read_link(name)
            if link_target is None:
                continue
            pkg_dir = link_target
            editable = True
        elif is_leftover(entry.name):
            continue
        elif entry.is_dir() or entry.is_symlink():
            name = entry.name
            pkg_dir = entry.resolve() if entry.is_symlink() else entry
            editable = entry.is_symlink()
        else:
            continue

        if name in seen:
            continue
        seen.add(name)

        results.append(_package_record(name, pkg_dir, editable=editable))
    return results


def is_gone(entry: Any) -> bool:
    """Whether ``entry`` of a manifest is only there for the configs that still name it."""
    return isinstance(entry, dict) and bool(
        entry.get("gone") or entry.get("replaced_by")
    )


def is_shown(entry: Any) -> bool:
    """Whether a list that a user reads has ``entry`` of a manifest: it is not gone, and
    does not say ``listed: false``."""
    return not is_gone(entry) and not (
        isinstance(entry, dict) and entry.get("listed") is False
    )


def get_package_modules(package_name: str, module_type: str) -> list[dict]:
    """Get modules of a specific type from a package manifest, without those that are gone.

    Args:
        package_name: Name of the installed package.
        module_type: One of "tools", "plugins", "llm_presets", "creatures", "terrariums".

    Returns:
        List of module definition dicts from the manifest, or [] if not found.
    """
    pkg_root = get_package_root(package_name)
    if pkg_root is None:
        return []
    manifest = _load_manifest(pkg_root)
    listed = manifest.get(module_type, [])
    if not isinstance(listed, list):
        return listed
    return [entry for entry in listed if not is_gone(entry)]
