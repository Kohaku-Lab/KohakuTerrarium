"""Which releases of KT stay in ``runtime/versions/``, and the removal of the others.

One rule, however a release came: once the active one has started well, those started
last stay beside it to go back to, as many as ``update.keep-versions`` says. The active, the
running and the pinned one never go, nor a folder the launcher did not unpack, nor one
that a program runs from. Of the runtimes, and of the versions of a package, only the one
that the commands start stays.
"""

import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.launcher import settings as _settings
from kohakuterrarium.launcher._lock import LockBusy, UpdateLock
from kohakuterrarium.launcher.log import get_logger
from kohakuterrarium.launcher.package_install import package_install
from kohakuterrarium.launcher.paths import (
    lock_path,
    terminal_dir,
    version_dir,
    versions_dir,
)
from kohakuterrarium.launcher.pointer import read_active_pointer
from kohakuterrarium.launcher.runtimes import older_copies, older_runtimes
from kohakuterrarium.launcher.tree_ops import read_manifest, runs_here
from kohakuterrarium.launcher.update_runner import package_version

# A file in a release; its time is when that release last started well.
STARTED = "started"
# What is being deleted is first called this, and is no release from then on.
REMOVED = ".removed.partial"

LSOF = "/usr/sbin/lsof"
LSOF_SECONDS = 60


@dataclass(frozen=True)
class Spare:
    """A release KT can do without; ``last_start`` is 0 when none is known."""

    version: str
    path: Path
    last_start: float


def running_release() -> str | None:
    """The release this process runs from; None when KT runs from anywhere else."""
    here, root = Path(__file__).resolve(), versions_dir().resolve()
    return here.relative_to(root).parts[0] if here.is_relative_to(root) else None


def spare_releases() -> list[Spare]:
    """Every release that may go, the one to go back to first."""
    active = read_active_pointer()
    root = versions_dir()
    if active is None or not root.is_dir():
        return []
    needed = {active.version, running_release(), _settings.load().pinned_version}
    ranked = []
    for folder in root.iterdir():
        said = _unpacked_here(folder)
        if said and folder.name not in needed:
            spare = Spare(folder.name, folder, _last_start(folder))
            built = str(said.get("generated_at") or "")
            ranked.append(((spare.last_start, runs_here(folder), built), spare))
    ranked.sort(key=lambda one: one[0], reverse=True)
    return [spare for _rank, spare in ranked]


def release_started() -> None:
    """The running release started well: older ones that are left over go."""
    note_start()
    tidy()


def note_start() -> None:
    """Remember that the running release started well just now."""
    version = running_release()
    if version is None:
        return
    try:
        (version_dir(version) / STARTED).touch()
    except FileNotFoundError:
        return  # the command removed the release it ran from
    except OSError as e:
        get_logger().warning("keeping: cannot note the start of %s: %s", version, e)


def tidy() -> None:
    """Delete the releases beyond those to keep, if the active one has started well."""
    version = running_release()
    active = read_active_pointer()
    if version is None or active is None or active.version != version:
        return
    if _last_start(version_dir(version)):
        for spare in _surplus():
            if remove_folder(spare.path, lambda gone=spare: gone in _surplus()):
                get_logger().info("keeping: removed %s", spare.path)
    for rest in versions_dir().glob(f"*{REMOVED}"):
        shutil.rmtree(rest, ignore_errors=True)


def tidy_runtimes() -> None:
    """Delete the runtimes of the terminal install that nothing runs from; for who knows
    that the commands start the current one (``hosting/installs/follow.py``)."""
    for folder in older_runtimes():
        if remove_folder(folder, lambda gone=folder: gone in older_runtimes()):
            get_logger().info("keeping: removed %s", folder)
    for rest in terminal_dir().glob(f"*{REMOVED}"):
        shutil.rmtree(rest, ignore_errors=True)


def tidy_copies() -> None:
    """Delete the versions of a package that nothing runs from, once this process is of
    the one that the package manager has put here."""
    if not is_newest_copy():
        return
    for folder in older_copies():
        if folder.name.endswith(REMOVED):
            shutil.rmtree(folder, ignore_errors=True)
        elif remove_folder(folder, is_newest_copy):
            get_logger().info("keeping: removed %s", folder)


def is_newest_copy() -> bool:
    """Whether this process runs from the version that the package manager has put here."""
    package = package_install()
    if package is None or package.copy is None:
        return False
    return package.copy.name == package_version(package)


def remove_folder(folder: Path, may_go: Callable[[], bool]) -> bool:
    """Delete ``folder`` as a whole, or leave it whole: in use, or not ``may_go`` any more."""
    if in_use(folder):
        return False
    aside = folder.with_name(f"{folder.name}{REMOVED}")
    shutil.rmtree(aside, ignore_errors=True)
    try:
        with UpdateLock(lock_path()):
            if not may_go():
                return False
            folder.rename(aside)
    except (LockBusy, OSError) as e:
        get_logger().info("keeping: %s stays: %s", folder, e)
        return False
    shutil.rmtree(aside, ignore_errors=True)
    return True


def in_use(folder: Path) -> bool:
    """Whether a program has a library in ``folder`` loaded, as every running KT has."""
    match sys.platform:
        case "win32":
            return any(_is_loaded(library) for library in _libraries(folder))
        case "darwin":
            return _open_on_macos(folder)
        case _:
            return _mapped_on_linux(folder)


def _surplus() -> list[Spare]:
    return spare_releases()[_settings.load().update.keep_versions :]


def _last_start(folder: Path) -> float:
    try:
        return (folder / STARTED).stat().st_mtime
    except OSError:
        return 0.0


def _unpacked_here(folder: Path) -> dict:
    """What the release in ``folder`` says of itself; empty when it is none of ours: a
    copy under another name, a link, or anything else somebody put there."""
    if folder.resolve() != versions_dir().resolve() / folder.name:
        return {}
    said = read_manifest(folder)
    ours = said.get("name") == "kohakuterrarium" and said.get("version") == folder.name
    return said if ours else {}


def _libraries(folder: Path) -> Iterator[Path]:
    for root, _folders, files in os.walk(folder):
        for name in files:
            if name.lower().endswith((".pyd", ".dll", ".exe")):
                yield Path(root, name)


def _is_loaded(library: Path) -> bool:
    """Windows lets nobody write to a library while a program runs it."""
    try:
        with library.open("r+b"):
            return False
    except PermissionError:
        return True
    except OSError:
        return False


def _mapped_on_linux(folder: Path) -> bool:
    inside = f"{folder.resolve()}{os.sep}"
    for maps in Path("/proc").glob("[0-9]*/maps"):
        try:
            if inside in maps.read_text(errors="replace"):
                return True
        except OSError:
            continue
    return False


def _open_on_macos(folder: Path) -> bool:
    """Counts as used when the system does not tell."""
    try:
        told = subprocess.run(
            [LSOF, "-n", "-P", "-w", "-F", "n", "-u", str(os.getuid())],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=LSOF_SECONDS,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return True
    return not told or f"\nn{folder.resolve()}{os.sep}" in told


__all__ = [
    "Spare",
    "in_use",
    "is_newest_copy",
    "note_start",
    "release_started",
    "remove_folder",
    "running_release",
    "spare_releases",
    "tidy",
    "tidy_copies",
    "tidy_runtimes",
]
