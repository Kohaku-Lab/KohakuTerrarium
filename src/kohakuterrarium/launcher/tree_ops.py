"""Manage side-by-side release trees and the active-version pointer.

Installed releases live under ``runtime/versions`` while an atomically replaced
JSON pointer selects the release to launch. Partial directories are promoted
only after structural validation, and rollback does not touch their contents.
"""

import datetime as _dt
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from kohakuterrarium.launcher.log import get_logger
from kohakuterrarium.launcher.paths import (
    manifest_path,
    python_for,
    site_packages_dir,
    version_dir,
    versions_dir,
)
from kohakuterrarium.launcher.pointer import (
    ActivePointer,
    clear_active_pointer,
    note_left,
    read_active_pointer,
    write_active_pointer,
)
from kohakuterrarium.launcher.tags import current_py_abi_tag
from kohakuterrarium.launcher.versions import version_key

COMPILE_SECONDS = 300
# How long Windows may refuse to move a folder: virus scanners read what is new in it.
HELD_SECONDS = 5.0


class TreeOpError(RuntimeError):
    """Report a release-tree lifecycle failure suitable for user display."""


class HeldError(TreeOpError):
    """A program has files of a release open, and Windows lets nobody move them."""


# The first format of accounts, as a release's manifest names it, with limits to folders.
LIMITED_ACCOUNTS = 3


def partial_dir_for(version: str) -> Path:
    return version_dir(f"{version}.partial")


def _move(tree: Path, target: Path) -> None:
    """Give ``tree`` the name ``target``. A folder of libraries that run can be moved on
    Windows too, one with a file that is open cannot."""
    until = time.monotonic() + HELD_SECONDS
    while True:
        try:
            tree.replace(target)
            return
        except PermissionError:
            if sys.platform != "win32" or time.monotonic() >= until:
                raise
            time.sleep(0.1)


def promote_partial(version: str) -> Path:
    """Replace any existing release with its validated partial tree; one that is in use
    where that forbids it stays as it is."""
    partial = partial_dir_for(version)
    final = version_dir(version)
    if not partial.is_dir():
        raise TreeOpError(f"no partial dir to promote: {partial}")
    before = partial_dir_for(f"{version}.before")
    shutil.rmtree(before, ignore_errors=True)
    try:
        if final.exists():
            _move(final, before)
        _move(partial, final)
    except OSError as e:
        if before.exists() and not final.exists():
            before.replace(final)
        # the folder they are in was written to just now, so no right is missing
        held = sys.platform == "win32" and isinstance(e, PermissionError)
        kind = HeldError if held else TreeOpError
        raise kind(f"promote_partial failed: {e}") from e
    shutil.rmtree(before, ignore_errors=True)
    return final


def remove_partial(version: str) -> None:
    """Remove a version's partial directory if it exists."""
    p = partial_dir_for(version)
    if p.exists():
        shutil.rmtree(p, ignore_errors=True)


def remove_tree(tree: Path) -> None:
    """Remove a release as a whole; one with a file that is open stays as it is. What
    runs from it keeps its libraries, whose files go with the next sweep."""
    aside = tree.with_name(f"{tree.name.removesuffix('.partial')}.removed.partial")
    try:
        if tree != aside:
            shutil.rmtree(aside, ignore_errors=True)
            _move(tree, aside)
    except OSError as e:
        get_logger().info("tree_ops: %s stays: %s", tree, e)
        return
    shutil.rmtree(aside, ignore_errors=True)


def sweep_stale_partials() -> list[str]:
    """Remove all partial release directories and return their names."""
    root = versions_dir()
    if not root.is_dir():
        return []
    removed: list[str] = []
    for entry in root.iterdir():
        if entry.is_dir() and entry.name.endswith(".partial"):
            shutil.rmtree(entry, ignore_errors=True)
            removed.append(entry.name)
    return removed


def list_installed_versions() -> list[ActivePointer]:
    """All installed versions (excluding partials), newest install first.

    Each entry's ``installed_at`` is read from the version's own
    ``manifest.json`` if present, else from the directory mtime.
    """
    root = versions_dir()
    if not root.is_dir():
        return []
    out: list[ActivePointer] = []
    for entry in root.iterdir():
        if not entry.is_dir() or entry.name.endswith(".partial"):
            continue
        ptr = _read_version_manifest(entry)
        if ptr is None:
            ptr = ActivePointer(
                version=entry.name,
                build_id="",
                installed_at=_iso_from_mtime(entry),
            )
        out.append(ptr)
    out.sort(key=lambda p: p.installed_at, reverse=True)
    return out


def read_manifest(version_root: Path) -> dict:
    """What a release tree says about itself; empty when it says nothing readable."""
    try:
        raw = json.loads(manifest_path(version_root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def session_format(version: str) -> int:
    """The newest format of session files that an installed release reads; 0 when it does
    not say, as those before 3.0."""
    said = read_manifest(version_dir(version)).get("session_format")
    return said if isinstance(said, int) else 0


def knows_limited_accounts(version: str) -> bool:
    """Whether an installed release keeps an account to the folders open to it."""
    said = read_manifest(version_dir(version)).get("account_format")
    return isinstance(said, int) and said >= LIMITED_ACCOUNTS


def runs_here(version_root: Path) -> bool:
    """Whether a release is there and for this Python, or does not say for which."""
    abi = read_manifest(version_root).get("py_abi")
    return site_packages_dir(version_root).is_dir() and abi in (
        None,
        current_py_abi_tag(),
    )


def runnable_versions() -> list[ActivePointer]:
    """The installed versions this Python can run, newest install first."""
    return [p for p in list_installed_versions() if runs_here(version_dir(p.version))]


def highest_runnable() -> ActivePointer | None:
    """The installed release with the highest version that this Python can run."""
    rank = lambda pointer: version_key(pointer.version) or ()
    return max(runnable_versions(), key=rank, default=None)


def _read_version_manifest(version_root: Path) -> ActivePointer | None:
    raw = read_manifest(version_root)
    if not raw:
        return None
    version = raw.get("version") or version_root.name
    return ActivePointer(
        version=str(version),
        build_id=str(raw.get("build_id") or ""),
        installed_at=str(raw.get("generated_at") or _iso_from_mtime(version_root)),
    )


def _iso_from_mtime(p: Path) -> str:
    try:
        ts = _dt.datetime.fromtimestamp(p.stat().st_mtime, tz=_dt.timezone.utc)
    except OSError:
        return ""
    return ts.isoformat(timespec="seconds")


_VERSION_RE = re.compile(
    r"""^__version__\s*=\s*['"]([^'"]+)['"]""",
    re.MULTILINE,
)


def smoke_test_tree(version_root: Path) -> str:
    """Validate an extracted release structurally and return its version.

    The release must contain site-packages and the framework package. Briefcase
    cannot reliably launch an import subprocess because its isolated path file
    ignores ``PYTHONPATH`` and its executable is an application stub, so this
    check inspects package files directly. A missing version assignment returns
    ``<no-version>``; missing or unreadable package structure raises
    :class:`TreeOpError`.
    """
    site = site_packages_dir(version_root)
    if not site.is_dir():
        raise TreeOpError(f"site-packages missing at {site}")
    init = site / "kohakuterrarium" / "__init__.py"
    if not init.is_file():
        raise TreeOpError(f"kohakuterrarium package not found at {init}")
    try:
        text = init.read_text(encoding="utf-8")
    except OSError as e:
        raise TreeOpError(f"could not read {init}: {e}") from e
    match = _VERSION_RE.search(text)
    if match:
        return match.group(1)
    return "<no-version>"


def compile_release(version_root: Path) -> None:
    """Write the bytecode of a release, so that its first start does not wait for it.

    Only where this process is a Python that can be started; Python itself writes what
    is missing.
    """
    if not Path(sys.executable or "").stem.lower().startswith("python"):
        return
    modules = site_packages_dir(version_root)
    try:
        subprocess.run(
            [sys.executable, "-I", "-m", "compileall", "-qq", "-j4", str(modules)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=COMPILE_SECONDS,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError) as e:
        get_logger().warning("tree_ops: no bytecode for %s: %s", modules, e)


def revert_active_pointer() -> ActivePointer:
    """Find the latest non-active version that runs here and point at it.

    Returns the new pointer. Raises :class:`TreeOpError` when there's
    no candidate (only the active version is installed, or none at all).
    """
    current = read_active_pointer()
    candidates = [
        p
        for p in runnable_versions()
        if p.version != (current.version if current else None)
    ]
    if not candidates:
        raise TreeOpError("no prior version available to roll back to")
    target = candidates[0]
    write_active_pointer(target.version, target.build_id)
    if current is not None:
        note_left(current)
    return target


def active_install_path() -> Path | None:
    """Return ``versions/<active>/`` if the pointer resolves, else ``None``."""
    ptr = read_active_pointer()
    if ptr is None:
        return None
    candidate = version_dir(ptr.version)
    return candidate if candidate.is_dir() else None


def python_for_active() -> Path:
    """Return the interpreter path used for active-release probes."""
    return python_for(versions_dir())


__all__ = [
    "HeldError",
    "TreeOpError",
    "ActivePointer",
    "read_active_pointer",
    "read_manifest",
    "write_active_pointer",
    "clear_active_pointer",
    "partial_dir_for",
    "promote_partial",
    "remove_partial",
    "remove_tree",
    "sweep_stale_partials",
    "list_installed_versions",
    "runnable_versions",
    "highest_runnable",
    "runs_here",
    "smoke_test_tree",
    "compile_release",
    "revert_active_pointer",
    "active_install_path",
    "python_for_active",
]
