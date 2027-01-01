"""Studio catalog — package operations (install / uninstall / update / show).

Wraps the low-tier package library with transport-neutral operations shared by
HTTP and CLI adapters. Functions return plain values so presentation and error
rendering remain outside the catalog layer.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from kohakuterrarium.errors import LibraryVersionError, PackageLibrariesError
from kohakuterrarium.packages.in_use import old_code
from kohakuterrarium.packages.installed.needed import notes_on_use
from kohakuterrarium.packages.installed.report import Report
from kohakuterrarium.packages.locations import get_package_root, installed_name
from kohakuterrarium.packages.locations import packages_dir as _locations_packages_dir
from kohakuterrarium.packages.manifest import _load_manifest, manifest_notes
from kohakuterrarium.packages.resolve import resolve_any_path, resolve_package_path
from kohakuterrarium.packages.walk import list_packages, missing_packages
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.atomic import read_all
from kohakuterrarium.utils.secrets import hide_logins

told_apart = deferred("kohakuterrarium.utils.refusal:told_apart")
can_update = deferred("kohakuterrarium.packages.installed.record:can_update")
complete_package = deferred("kohakuterrarium.packages.install:complete_package")
head_commit = deferred("kohakuterrarium.packages.git_backend:head_commit")
in_all_languages = deferred("kohakuterrarium.core.config.words:in_all_languages")
installs_again = deferred("kohakuterrarium.packages.installed.record:installs_again")
install_package_spec = deferred("kohakuterrarium.packages.install:install_package_spec")
newer_packages = deferred("kohakuterrarium.packages.installed.newer:newer_packages")
lacking = deferred("kohakuterrarium.packages.libraries.restore:lacking")
read_record = deferred("kohakuterrarium.packages.installed.record:read_record")
untried_note = deferred("kohakuterrarium.packages.installed.record:untried_note")
uninstall_package = deferred("kohakuterrarium.packages.install:uninstall_package")
update_package = deferred("kohakuterrarium.packages.install:update_package")
invalidate_scan_caches = deferred(
    "kohakuterrarium.studio.catalog.packages.scan:invalidate_scan_caches"
)


def list_installed_packages() -> list[dict]:
    """Return installed package manifests through the Studio catalog boundary."""
    return list_packages()


def packages_with_state() -> list[dict]:
    """The installed packages, each with whether it ``updates``, the Python libraries it
    ``lacks``, and its ``problem`` as ``text`` and ``said`` when it cannot be read.

    ``tag`` is the version it was taken at and ``pinned`` whether that one was asked for;
    ``newer`` says what is there beyond it, its ``version`` empty for a git repository.
    """
    packages = list_packages()
    newer = newer_packages(packages)
    return [
        package
        | {
            "problem": problem and {"text": problem, "said": in_all_languages(problem)},
            "updates": not package["editable"] and can_update(Path(package["path"])),
            "lacks": lacking(Path(package["path"])),
            "tag": str(record.get("version") or ""),
            "pinned": bool(record.get("pinned")),
            "newer": _newer_record(newer.get(package["name"])),
        }
        for package in packages
        for record in (_taken(package),)
        for problem in (package["problem"],)
    ]


def _taken(package: dict) -> dict:
    """The record of an installed package; empty for a linked folder."""
    return (not package["editable"] and read_record(Path(package["path"]))) or {}


def _newer_record(newer: Any) -> dict | None:
    return newer and {"version": newer.version, "linked": not newer.command}


def list_missing_packages() -> list[dict]:
    """The packages that are links to a folder that is not there."""
    return missing_packages()


def packages_dir() -> Path:
    """Return the configured package root without exposing location internals."""
    return _locations_packages_dir()


@dataclass
class Installed:
    """An installed package and what there is to tell about it.

    It is not ``complete`` while Python libraries are missing; ``new_code`` is set when
    other Python code took the place of the one that was there.
    """

    name: str
    notes: list[str] = field(default_factory=list)
    complete: bool = True
    new_code: bool = False

    def told(self) -> list[dict]:
        """The notes for a page, each ``text`` and ``said``, as :func:`in_all_languages`
        gives it."""
        return [{"text": note, "said": in_all_languages(note)} for note in self.notes]


# What a command says after it changed the code of a package.
NEW_CODE = (
    "What starts from now on uses the new version. A server or app that is running takes "
    "it in by itself once its creatures have finished; open a KT in a terminal again."
)


def note_old_code(done: Installed) -> None:
    """Add to the notes when this process still runs the former code (blocking)."""
    if done.name in old_code()["packages"]:
        done.notes.append(
            f"KT uses the new Python code of {done.name} after its next start"
        )


def package_notes(name: str) -> list[str]:
    """What is worth knowing about an installed package before it is used."""
    root = get_package_root(name)
    if root is None:
        return []
    untried = untried_note(name)
    return [
        *([untried] if untried else []),
        *manifest_notes(root),
        *notes_on_use(root, _load_manifest(root), name),
    ]


def install_package_op(
    source: str,
    editable: bool = False,
    name: str | None = None,
    *,
    deps: str = "auto",
) -> str:
    """Install a package and return its registered name.

    Exceptions remain transport-neutral. An installation invalidates discovery
    caches so newly declared creatures and terrariums are visible on the next
    catalog read, also one whose Python libraries are missing.
    """
    try:
        return install_package_spec(
            source, editable=editable, name_override=name, deps=deps
        )
    finally:
        invalidate_scan_caches()


def install_and_tell(
    source: str,
    editable: bool = False,
    name: str | None = None,
    *,
    deps: str = "auto",
) -> Installed:
    """Install a package and what it needs, with everything there is to tell.

    Missing Python libraries are a note here, for the package is in place.
    """
    report, missing = Report(), []
    try:
        name = install_package_spec(
            source, editable=editable, name_override=name, deps=deps, report=report
        )
    except PackageLibrariesError as error:
        name, missing = error.package, [str(error)]
    finally:
        invalidate_scan_caches()
    notes = [*missing, *report.notes, *package_notes(name)]
    return Installed(
        name, [hide_logins(note) for note in notes], not missing, bool(report.new_code)
    )


def install_failed(error: Exception) -> str:
    """What to tell of a failed install; one that a server refused says so itself."""
    text = hide_logins(str(error))
    if isinstance(error, LibraryVersionError) or told_apart(text):
        return text
    return f"Install failed: {text}"


def uninstall_package_op(name: str, *, report: Report | None = None) -> bool:
    """Uninstall a package and invalidate discovery only when removal occurs."""
    removed = uninstall_package(name, report=report)
    if removed:
        invalidate_scan_caches()
    return removed


def normalize_package_name(target: str) -> str:
    """Normalize package references and paths to a bare package name."""
    target = target.strip()
    if not target:
        return ""
    if target.startswith("@"):
        target = target[1:]
    if "/" in target:
        target = target.split("/", 1)[0]
    return target


# How the answer about a package begins that had nothing new to get, or has no updates.
NEWEST = "Already the newest: "
SKIPPED = "Skipped "


def update_package_op(name: str) -> tuple[int, str]:
    """Update one git-backed package and return a CLI-style result tuple.

    Editable and non-git packages are intentional skips rather than failures.
    """
    code, message, updated = update_and_tell(name)
    return code, "\n".join([message, *updated.notes])


def update_and_tell(name: str) -> tuple[int, str, Installed]:
    """The exit code, a line about what became of the update, and the package.

    One that has no updates, or none to get, still gets the libraries it lacks.
    """
    name = installed_name(name) or name
    pkg = next((one for one in list_packages() if one["name"] == name), None)
    if not pkg:
        return 1, f"Package not found: {name}", Installed(name)
    root, report = Path(pkg["path"]), Report()
    lacked = lacking(root)
    # The version that was asked for stays, and only its libraries are fetched.
    stays = bool(lacked and _pinned_to(name))
    follows = not pkg["editable"] and can_update(root) and not stays
    if not follows and not lacked:
        kind = "editable" if pkg["editable"] else "non-git"
        return 0, f"{SKIPPED}{kind} package: {name}", Installed(name)

    was, missing = _taken_at(root), []
    try:
        if follows:
            update_package(name, report=report)
        else:
            complete_package(name, report=report)
    except PackageLibrariesError as error:
        missing = [str(error)]
    except LibraryVersionError as error:
        return 1, str(error), Installed(name)
    except Exception as e:
        return 1, f"Failed to update {name}: {e}", Installed(name)
    finally:
        # A new revision may change what the manifest offers.
        invalidate_scan_caches()
    if follows and not (lacked or report.libraries) and was == _taken_at(root):
        return 0, f"{NEWEST}{name}", Installed(name, list(report.notes))
    notes = [*missing, *report.notes, *package_notes(name)]
    done = Installed(
        name,
        [hide_logins(note) for note in notes],
        not missing,
        bool(report.new_code or report.libraries),
    )
    return int(bool(missing)), f"Updated: {name}", done


def _taken_at(root: Path) -> tuple:
    """The version and the commit of an installed package; a copy has no repository."""
    record = read_record(root) or {}
    commit = head_commit(root) if (root / ".git").exists() else ""
    return record.get("version"), record.get("ref"), commit


def _pinned_to(name: str) -> str:
    """The version of an installed package that the user asked for, or nothing."""
    root = get_package_root(name)
    record = (read_record(root) if root is not None else None) or {}
    return str(record.get("version") or "") if record.get("pinned") else ""


def update_all_packages_op() -> tuple[int, list[str], int, int]:
    """Update all eligible packages and aggregate messages and counts."""
    done = update_all_and_tell()
    return done.code, done.messages, done.updated, done.skipped


@dataclass
class UpdatedAll:
    """What became of an update of all packages; ``code`` is that of a command, and
    ``new_code`` names those whose Python code is another one now."""

    code: int = 0
    messages: list[str] = field(default_factory=list)
    updated: int = 0
    skipped: int = 0
    new_code: list[str] = field(default_factory=list)


def update_all_and_tell() -> UpdatedAll:
    """Update every package that can be, one after the other."""
    packages = list_packages()
    if not packages:
        return UpdatedAll(messages=[f"No packages installed in {packages_dir()}"])

    done = UpdatedAll()
    for pkg in packages:
        pinned = _pinned_to(pkg["name"])
        if pinned and not lacking(Path(pkg["path"])):
            stays = f"{SKIPPED}pinned package: {pkg['name']} stays at {pinned}"
            done.messages.append(stays)
            done.skipped += 1
            continue
        code, message, one = update_and_tell(pkg["name"])
        done.messages.append("\n".join([message, *one.notes]))
        if one.new_code:
            done.new_code.append(one.name)
        if code:
            done.code = code
        elif message.startswith((NEWEST, SKIPPED)):
            done.skipped += 1
        else:
            done.updated += 1
    return done


def _names(entries: list | None) -> list[str]:
    """The names of the parts a creature config lists under one key."""
    return [
        entry.get("name", "unknown") if isinstance(entry, dict) else str(entry)
        for entry in entries or []
    ]


def load_agent_info(agent_path: str) -> tuple[int, dict | str]:
    """Load summary metadata and sibling files for a creature folder or ``@pkg`` ref.

    The result uses a CLI-style ``(return_code, payload)`` tuple so callers can
    render either the structured success value or an error string.
    """
    try:
        path = resolve_any_path(agent_path)
    except (FileNotFoundError, ValueError) as e:
        return 1, str(e)
    if not path.exists():
        return 1, f"Agent path not found: {agent_path}"

    config_file = path / "config.yaml"
    if not config_file.exists():
        config_file = path / "config.yml"
        if not config_file.exists():
            return 1, f"No config.yaml found in {agent_path}"

    try:
        config = yaml.safe_load(read_all(config_file, encoding="utf-8"))
    except Exception as e:
        return 1, f"Error reading config: {e}"

    files_out: list[str] = sorted(f.name for f in path.iterdir() if f.is_file())

    return 0, {
        "name": config.get("name", path.name),
        "description": config.get("description", ""),
        "model": config.get("model", ""),
        "tools": _names(config.get("tools")),
        "subagents": _names(config.get("subagents")),
        "plugins": _names(config.get("plugins")),
        "files": files_out,
    }


def resolve_edit_target(target: str) -> tuple[int, Path | str]:
    """Resolve a package reference to the first supported config file.

    The returned tuple contains either the resolved path or a transport-neutral
    error message.
    """
    if not target.startswith("@"):
        target = "@" + target

    try:
        path = resolve_package_path(target)
    except (FileNotFoundError, ValueError) as e:
        return 1, str(e)

    config_file: Path | None = None
    for name in ("config.yaml", "config.yml", "terrarium.yaml", "terrarium.yml"):
        candidate = path / name
        if candidate.exists():
            config_file = candidate
            break

    if config_file is None:
        # Direct file references are valid when no conventional config exists
        # beneath the resolved path.
        if path.is_file():
            config_file = path
        else:
            return 1, f"No config file found in: {path}"

    return 0, config_file
