"""KT's record inside an installed package: where it is from, and the files it came with."""

import json
import time
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from kohakuterrarium.errors import PackageError
from kohakuterrarium.packages.fingerprint import INFO_NAME, file_digests, fingerprint
from kohakuterrarium.packages.locations import (
    bundled_pins,
    get_package_root,
    packages_dir,
    read_link,
)
from kohakuterrarium.packages.manifest import _load_manifest
from kohakuterrarium.packages.marketplace import marketplace
from kohakuterrarium.packages.sources import GIT, kind_of
from kohakuterrarium.utils.file.atomic import read_all, write_json
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.secrets import hide_logins

logger = get_logger(__name__)


def write_record(
    root: Path,
    *,
    source: str = "",
    ref: str | None = None,
    spec: str | None = None,
    source_alias: str | None = None,
    pinned: bool = False,
    version: str | None = None,
    framework: str | None = None,
    brought: str | None = None,
) -> None:
    """Note what the user asked for, not only what was resolved, without a login.

    Written while ``root`` is as it came. ``pinned`` is true only when the user named a
    version: every marketplace install resolves to a ``ref``. ``framework`` is the
    KohakuTerrarium range the author names, ``brought`` the fingerprint of a package
    that came with this build.
    """
    record = {
        "source": without_login(source),
        "ref": ref,
        "spec": spec,
        "source_alias": source_alias,
        "pinned": pinned,
        "version": version,
        "framework": framework,
        "brought": brought,
        "written": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "files": file_digests(root),
    }
    try:
        write_json(root / INFO_NAME, record)
    except OSError as error:
        # The package works without it.
        logger.warning(
            "Failed to write the record of a package", path=str(root), error=str(error)
        )


def read_record(root: Path) -> dict | None:
    """The record of the package at ``root``; None without a readable one.

    That of an older KT may hold the login of its address; it is left out.
    """
    try:
        record = json.loads(read_all(root / INFO_NAME, encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(record, dict):
        return None
    return record | {"source": without_login(str(record.get("source") or ""))}


def without_login(address: str) -> str:
    """``address`` without a user name, password or token in it."""
    address = hide_logins(address)
    if not address.startswith(("http://", "https://")):
        return address
    return urlunsplit((*urlsplit(address)[:3], "", ""))


def can_update(root: Path) -> bool:
    """Whether the package at ``root`` came from git or from the marketplace."""
    if (root / ".git").exists() and _has_remote(root / ".git"):
        return True
    record = read_record(root) or {}
    if (spec := record.get("spec")) and marketplace.is_spec(spec):
        return True
    # A version of a repository that came as KT's own copy.
    return bool(record.get("ref")) and kind_of(record["source"]) == GIT


def _has_remote(git: Path) -> bool:
    """Whether a repository was cloned from somewhere; true when that cannot be told."""
    try:
        return '[remote "' in read_all(git / "config", encoding="utf-8")
    except (OSError, UnicodeError):
        return True


def installs_again(name: str) -> str:
    """What installs the package as it is now, its version included; empty for a linked
    or copied one. An address is given without what may sign in with it."""
    root = get_package_root(name)
    record = read_record(root) if root is not None else None
    if not record:
        return ""
    spec, version = record.get("spec"), record.get("version")
    if spec and marketplace.is_spec(spec):
        alias, entry, _ = marketplace.parse_spec(spec)
        where = f"@{alias}/{entry}" if alias else f"@{entry}"
        return f"{where}@{version}" if version else where
    pin = f"@{record['ref']}" if record.get("pinned") and record.get("ref") else ""
    return f"{record['source']}{pin}" if record["source"] else ""


def comes_from(name: str) -> str:
    """Where anybody else gets the package: ``@name``, or an address; empty for one of
    this computer alone."""
    root = get_package_root(name)
    record = (read_record(root) if root is not None else None) or {}
    spec = record.get("spec")
    if spec and marketplace.is_spec(spec):
        alias, entry, _ = marketplace.parse_spec(spec)
        if alias in (None, marketplace.DEFAULT_SOURCE_ALIAS):
            return f"@{entry}"
    source = str(record.get("source") or "")
    if source.startswith("file:") or Path(source).exists():
        return ""
    return source


def untried_note(name: str) -> str:
    """The note for an installed package whose author has not tried it with this KohakuTerrarium."""
    root = get_package_root(name)
    if root is None or read_link(name) is not None:
        return ""
    record = read_record(root) or {}
    try:
        manifest = {} if record.get("framework") else _load_manifest(root)
    except PackageError:
        return ""
    tried = record.get("framework") or manifest.get("framework")
    if not tried:
        return ""
    version = record.get("version") or manifest.get("version") or "it"
    note = marketplace.untried_note(name, str(version), str(tried))
    # This build brings it, or renews it at the next start.
    follows = name in bundled_pins() and not (root / ".git").exists()
    if note and follows and record.get("brought") == fingerprint(root):
        return ""
    return note


def changes_on_update(name: str) -> str:
    """What becomes of changed files of an installed package when it is updated.

    ``kept``: they stay, and where the new version has another one it takes that place
    and the user's is put aside. Empty: it has no updates, or is linked to a folder of
    the user.
    """
    root = get_package_root(name)
    if root is None or read_link(name) is not None or not can_update(root):
        return ""
    return "kept"


def note_on_change(path: str | Path) -> str:
    """One line for the agent that changed ``path``, a file of an installed package.

    Empty for every other file, also for one of a linked package: that is the folder
    somebody works in.
    """
    try:
        inside = Path(path).resolve().relative_to(packages_dir().resolve())
    except (OSError, ValueError):
        return ""
    if len(inside.parts) < 2:
        return ""
    name = inside.parts[0]
    after = (
        ", and an update that changes the same file puts this one aside"
        if changes_on_update(name)
        else ""
    )
    return (
        f"This file belongs to the installed package {name}: everybody on this KT uses "
        f"it{after}. A copy in the user's project "
        "(@/creatures, @/modules) can be changed without that."
    )


__all__ = [
    "can_update",
    "changes_on_update",
    "comes_from",
    "installs_again",
    "note_on_change",
    "read_record",
    "untried_note",
    "without_login",
    "write_record",
]
