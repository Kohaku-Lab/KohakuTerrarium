"""The Python libraries of installed packages, for the Python that runs KT now.

``kt install`` puts them beside one Python. When KT comes with a newer one, or an
installer replaced the folder they were in, :func:`bring_back` installs what is
missing again. Only for a KT that brings its own Python; blocking, for ``to_thread``.
"""

import importlib
import importlib.metadata
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path

from kohakuterrarium.errors import PackageError
from kohakuterrarium.launcher._lock import LockBusy, UpdateLock
from kohakuterrarium.launcher.paths import scheme_site_dirs
from kohakuterrarium.packages.libraries.state import (
    found_all,
    is_wanting,
    left_out,
    state_file,
)
from kohakuterrarium.packages.locations import get_package_root, is_local_project
from kohakuterrarium.packages.manifest import _install_python_deps, _load_manifest
from kohakuterrarium.packages.walk import list_packages
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.process.interpreter import python_command

requirements = deferred_module("packaging.requirements")

logger = get_logger(__name__)

RETRY_SECONDS = 300
RELEASE = Path(__file__).resolve().parents[3]
_ONE_PYTHON = re.compile(r"cp\d+t?")

_one_look = threading.Lock()
# what could not be installed, and when, for each state file
_failed: dict[Path, tuple[float, dict[str, str]]] = {}


def bring_back(
    tell: Callable[[list[str]], None] | None = None, *, again: bool = False
) -> dict[str, str]:
    """Install the missing libraries of installed packages.

    ``tell`` gets the names of these packages before the first is installed. Returns
    those that failed, with the reason; they are tried again at the next start, after
    a while, or with ``again``.
    """
    with _one_look:
        if not is_wanting():
            return {}
        at, failed = _failed.get(state_file(), (0.0, {}))
        if failed and not again and time.monotonic() - at < RETRY_SECONDS:
            return failed
        try:
            with _one_process():
                failed = _look(tell) if is_wanting() else {}
        except Exception:
            # KT starts without them
            logger.exception("Could not look at the libraries of packages")
            return {}
        _failed[state_file()] = (time.monotonic(), failed)
        return failed


def _look(tell: Callable[[list[str]], None] | None) -> dict[str, str]:
    importlib.invalidate_caches()
    unwanted = left_out()
    declared = {
        name: (root, needs)
        for name, root in _package_roots()
        if str(root) not in unwanted and (needs := list(_declared(root)))
    }
    useless = _built_for_another_python()
    lacking = {
        name: root
        for name, (root, needs) in declared.items()
        if useless or any(_is_missing(need) for need in needs)
    }
    if lacking and tell is not None:
        tell(sorted(lacking))
    if useless and lacking:
        _uninstall(useless)
    failed = {}
    for name, root in lacking.items():
        logger.info("Installing the libraries of a package again", package=name)
        try:
            _install_python_deps(root)
        except PackageError as error:
            failed[name] = str(error)
            logger.warning(
                "The libraries of a package are missing", package=name, error=str(error)
            )
    if not failed:
        found_all()
    return failed


def _package_roots() -> Iterator[tuple[str, Path]]:
    for package in list_packages():
        root = get_package_root(package["name"])
        if root is not None and not is_local_project(package["name"]):
            yield package["name"], root


def _declared(root: Path) -> Iterator[str]:
    """What a package asks pip for, one requirement or pip option each."""
    try:
        yield from map(str, _load_manifest(root).get("python_dependencies") or [])
    except PackageError:
        # The list of packages says that it cannot be read.
        pass
    listed = root / "requirements.txt"
    if listed.is_file():
        try:
            lines = listed.read_text(encoding="utf-8-sig").splitlines()
        except UnicodeError:
            # another encoding, which pip knows
            lines = [f"-r {listed}"]
        for line in lines:
            if line := re.sub(r"(^|\s)#.*", "", line).strip():
                yield line


def lacking(root: Path) -> list[str]:
    """The libraries that the package at ``root`` names and this Python does not have.

    What only pip can read, such as an address, is not among them.
    """
    found = []
    for need in _declared(root):
        try:
            one = requirements.Requirement(need)
        except requirements.InvalidRequirement:
            continue
        if one.marker is not None and not one.marker.evaluate({"extra": ""}):
            continue
        try:
            importlib.metadata.distribution(one.name)
        except importlib.metadata.PackageNotFoundError:
            found.append(one.name)
    return found


def _is_missing(need: str, *, extras: Iterable[str] = (), seen: set | None = None):
    """Whether this Python lacks ``need`` or what that needs itself; true for what only
    pip can read. ``extras`` are those the library that needs it was asked for with."""
    try:
        requirement = requirements.Requirement(need)
    except requirements.InvalidRequirement:
        return True
    marker = requirement.marker
    if marker and not any(marker.evaluate({"extra": e}) for e in ("", *extras)):
        return False
    try:
        found = importlib.metadata.distribution(requirement.name)
    except importlib.metadata.PackageNotFoundError:
        return True
    seen = set() if seen is None else seen
    key = (requirement.name, *sorted(requirement.extras))
    # what the release ships is complete
    if key in seen or Path(found.locate_file("")).resolve() == RELEASE:
        return False
    seen.add(key)
    return any(
        _is_missing(other, extras=requirement.extras, seen=seen)
        for other in found.requires or ()
    )


def _built_for_another_python() -> list[str]:
    """Libraries beside this Python that only another Python version can load."""
    folders = [str(folder) for folder in scheme_site_dirs()]
    return sorted(
        name
        for found in importlib.metadata.distributions(path=folders)
        if (name := found.metadata["Name"]) and not _loads_here(found)
    )


def _loads_here(found: importlib.metadata.Distribution) -> bool:
    tags = re.findall(r"^Tag: *\S+?-(\S+)-\S+$", found.read_text("WHEEL") or "", re.M)
    abis = {abi for tag in tags for abi in tag.split(".")}
    own = f"cp{sys.version_info.major}{sys.version_info.minor}"
    return not abis or any(
        not _ONE_PYTHON.fullmatch(abi) or abi.rstrip("t") == own for abi in abis
    )


def _uninstall(names: list[str]) -> None:
    command = [*python_command(), "-m", "pip", "uninstall", "--yes", *names]
    done = subprocess.run(command, capture_output=True)
    if done.returncode:
        said = done.stderr.decode(errors="replace")[-500:]
        logger.warning("Could not remove libraries of another Python", error=said)
    importlib.invalidate_caches()


@contextmanager
def _one_process() -> Iterator[None]:
    """Let one KT at a time install; the others wait and find it done."""
    while True:
        lock = UpdateLock(state_file().with_name(".lock"))
        try:
            lock.__enter__()
            break
        except LockBusy:
            time.sleep(0.2)
    try:
        yield
    finally:
        lock.__exit__()


__all__ = ["bring_back", "lacking"]
