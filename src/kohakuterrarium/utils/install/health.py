"""What is missing, does not fit or was damaged among the libraries of this KT."""

import csv
import importlib
import importlib.metadata as metadata
import re
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from kohakuterrarium.utils.install.kind import NAME, checkout_folder, started_by

try:
    from kohakuterrarium.utils.file.text.toml import tomllib
except ImportError:  # Python 3.10, and it can be what is missing
    tomllib = None
try:
    from packaging.requirements import InvalidRequirement, Requirement
    from packaging.utils import canonicalize_name
except ImportError:  # it can be what is missing
    Requirement = None

MISSING = "missing"
UNFIT = "unfit"
DAMAGED = "damaged"
MOVED = "moved"
NEWER = "newer"

_LIBRARY = re.compile(r"\.(py|pyd|so|dll|dylib)$")
_MODULE = re.compile(r"\.(py|pyd|so)$")
_TESTS = {"test", "tests"}


@dataclass(frozen=True)
class Fault:
    """One package that keeps KT from working, and why; a ``NEWER`` one does not yet."""

    package: str
    kind: str
    version: str = ""
    needs: str = ""


def _installed(package: str) -> metadata.Distribution | None:
    try:
        found = metadata.distribution(package)
        return found if found.metadata["Version"] else None
    except (metadata.PackageNotFoundError, KeyError, OSError, ValueError):
        return None


def _is_whole(package: metadata.Distribution) -> bool:
    """Whether the code that the package wrote down as its own is all there."""
    # ``Distribution.files`` leaves out the files that are gone.
    for name, _, size in csv.reader((package.read_text("RECORD") or "").splitlines()):
        parts = PurePosixPath(name).parts
        # A script beside the libraries is no code of theirs, and KT's own tree has none.
        if not _LIBRARY.search(name) or ".." in parts or _TESTS.intersection(parts):
            continue
        try:
            found = Path(package.locate_file(name)).stat().st_size
        except OSError:
            return False
        # Signing or stripping a compiled library changes its size.
        if name.endswith(".py") and size and found != int(size):
            return False
    return True


def _asked_by_kt(own: metadata.Distribution) -> list[str]:
    """What KT asks for. What an installer wrote down of a checkout is as old as that
    install, so there the file of the checkout says it."""
    folder = checkout_folder()
    if folder is not None and tomllib is not None:
        try:
            text = (folder / "pyproject.toml").read_text(encoding="utf-8")
            return tomllib.loads(text)["project"]["dependencies"]
        except (OSError, ValueError, KeyError):
            pass
    return own.requires or []


def _needs(texts: Iterable[str], extras: set[str]) -> Iterator[Requirement]:
    for text in texts:
        try:
            need = Requirement(text)
        except InvalidRequirement:
            continue
        # A name without a marker belongs to every install.
        chosen = need.marker is None or any(
            need.marker.evaluate({"extra": extra}) for extra in ("", *extras)
        )
        if chosen:
            yield need


def _is_newer(need: Requirement, version: str) -> bool:
    """Whether ``version`` is only above what KT is tested with.

    ``~=`` in the line of ``pyproject.toml`` says that a newer version breaks KT.
    """
    if any(spec.operator == "~=" for spec in need.specifier):
        return False
    failed = {
        spec.operator for spec in need.specifier if not spec.contains(version, True)
    }
    return failed <= {"<", "<="}


def _modules(package: metadata.Distribution) -> set[str]:
    """The topmost modules of ``package``, also those in a folder that several share."""
    paths = [file.parts for file in package.files or () if _MODULE.search(file.name)]
    folders = {parts[:-1] for parts in paths if parts[-1] == "__init__.py"}
    top = {f for f in folders if not any(f[:n] in folders for n in range(1, len(f)))}
    top |= {(parts[0].partition(".")[0],) for parts in paths if len(parts) == 1}
    return {
        ".".join(parts)
        for parts in top
        if not any(name in _TESTS or name.startswith("_") for name in parts)
    }


def _imports(package: metadata.Distribution) -> bool:
    """Whether the modules of ``package`` can be loaded; false when it names none."""
    names = sorted(_modules(package))
    try:
        for name in names:
            importlib.import_module(name)
    except Exception:
        return False
    return bool(names)


def _is_put_here() -> bool:
    """Whether an installer laid this code, rather than a checkout."""
    here = Path(__file__).resolve()
    return any(part in ("site-packages", "dist-packages") for part in here.parts)


def _made_for() -> Path | None:
    """The Python the ``kt`` beside this one was made for, when that is gone."""
    command = Path(sys.executable).with_name(
        "kt.exe" if sys.platform == "win32" else "kt"
    )
    python, _ = started_by(command)
    return python if python is not None and not python.exists() else None


def faults() -> list[Fault]:
    """Every package in the way of this KT, itself included; reads their file lists.

    How well the libraries of a library fit is left to them: only what KT asks for itself
    can be ``UNFIT``, or ``NEWER`` when it is only above KT's limit and can be loaded.
    ``MOVED``: the folder has another name than when KT was installed.
    """
    own = _installed(NAME)
    if own is None:
        return [Fault(NAME, DAMAGED)] if _is_put_here() else []
    if Requirement is None:
        return [Fault("packaging", MISSING)]
    found: dict[str, Fault] = {}
    if not _is_whole(own):
        found[NAME] = Fault(NAME, DAMAGED, own.version)
    elif gone := _made_for():
        found[NAME] = Fault(NAME, MOVED, own.version, str(gone))
    seen: set[tuple[str, str]] = set()
    waiting: list[tuple[metadata.Distribution, set[str]]] = [(own, set())]
    while waiting:
        parent, extras = waiting.pop()
        asked = _asked_by_kt(own) if parent is own else parent.requires or []
        for need in _needs(asked, extras):
            key = (canonicalize_name(need.name), ",".join(sorted(need.extras)))
            if key in seen:
                continue
            seen.add(key)
            if (package := _installed(need.name)) is None:
                found[key[0]] = Fault(need.name, MISSING, needs=str(need.specifier))
                continue
            waiting.append((package, set(need.extras)))
            fits = need.specifier.contains(package.version, prereleases=True)
            if parent is own and not fits:
                specifier = str(need.specifier)
                newer = _is_newer(need, package.version) and _imports(package)
                kind = NEWER if newer else UNFIT
                found[key[0]] = Fault(need.name, kind, package.version, specifier)
            elif not _is_whole(package):
                found.setdefault(key[0], Fault(need.name, DAMAGED, package.version))
    return sorted(
        found.values(), key=lambda fault: (fault.package != NAME, fault.package)
    )


def outdated() -> list[Fault]:
    """The libraries too old for what a checkout asks for since KT was installed from it.

    Reads only what changed since then, so that it can be asked at every start.
    """
    own = _installed(NAME)
    if own is None or Requirement is None or checkout_folder() is None:
        return []
    known = {str(need) for need in _needs(own.requires or [], set())}
    found = []
    for need in _needs(_asked_by_kt(own), set()):
        if str(need) in known or (package := _installed(need.name)) is None:
            continue
        version = package.version
        fits = need.specifier.contains(version, prereleases=True)
        if not fits and not _is_newer(need, version):
            found.append(Fault(need.name, UNFIT, version, str(need.specifier)))
    return found


__all__ = [
    "DAMAGED",
    "MISSING",
    "MOVED",
    "NEWER",
    "UNFIT",
    "Fault",
    "faults",
    "outdated",
]
