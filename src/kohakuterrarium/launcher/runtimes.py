"""The runtimes of the terminal install, each a Python (``python/``) with a launcher
(``bootstrap/``) in a folder of its own below ``runtime/terminal/``.

An installer puts a new one beside the others, and the commands start that one from then
on. What runs goes on in the folder it was started from. An install of KT 2 has its one
runtime directly in ``runtime/terminal/``.

The same holds for a package that brings its release packed: each version runs from a
folder in ``runtime/package/``, with the release and a copy of the Python of the package.
"""

import shutil
import sys
from collections.abc import Iterator
from pathlib import Path

from kohakuterrarium.launcher.package_install import (
    PackageInstall,
    mark_copy,
    package_install,
)
from kohakuterrarium.launcher.paths import (
    package_releases_dir,
    python_for,
    runtime_dir,
    site_packages_dir,
    terminal_dir,
)

# In ``runtime/terminal/``: the name of the folder whose runtime the commands start.
CURRENT = "current"
PYTHON, BOOTSTRAP = "python", "bootstrap"


def _is_runtime(folder: Path) -> bool:
    return (folder / PYTHON).is_dir() and (folder / BOOTSTRAP).is_dir()


def current_runtime() -> Path | None:
    """The runtime that the commands start; None without a terminal install."""
    root = terminal_dir()
    try:
        name = (root / CURRENT).read_text(encoding="utf-8").strip()
    except OSError:
        name = ""
    folder = root / name
    return folder if _is_runtime(folder) else None


def runtime_of(program: str | Path) -> Path | None:
    """The runtime that ``program`` belongs to; None when it is of another install."""
    root, place = terminal_dir().resolve(), Path(program).resolve()
    if not place.is_relative_to(root) or place == root:
        return None
    first = place.relative_to(root).parts[0]
    return root if first in (PYTHON, BOOTSTRAP) else root / first


def make_current() -> None:
    """Have the commands start the runtime that this process runs on, if it is one."""
    own = runtime_of(sys.executable)
    if own is None:
        return
    root = terminal_dir()
    fresh = root / f"{CURRENT}.new"
    fresh.write_text("" if own == root.resolve() else f"{own.name}\n", encoding="utf-8")
    fresh.replace(root / CURRENT)


def is_replaced(program: str | Path) -> bool:
    """Whether ``program`` lies in a runtime that the one of this process came after."""
    current, theirs = current_runtime(), runtime_of(program)
    if current is None or theirs is None:
        return False
    return runtime_of(sys.executable) == current.resolve() != theirs


def older_runtimes() -> Iterator[Path]:
    """The folders of runtimes that the commands do not start any more and this process
    does not run on. Of one of KT 2 its Python comes first, and the rest only once that
    is gone."""
    current, root = current_runtime(), terminal_dir()
    if current is None:
        return
    needed = {current.resolve(), runtime_of(sys.executable)}
    yield from (one for one in sorted(runtime_dir().glob("terminal.old*")))
    for folder in sorted(root.iterdir()):
        if _is_runtime(folder) and folder.resolve() not in needed:
            yield folder
    if root.resolve() not in needed:
        if (root / PYTHON).is_dir():
            yield root / PYTHON
        if (root / BOOTSTRAP).is_dir() and not (root / PYTHON).is_dir():
            yield root / BOOTSTRAP


def next_runtime(python: str, bootstrap: str) -> tuple[str, str]:
    """The interpreter and launcher that a new start of the KT on ``python`` uses, which
    an update may have put beside those."""
    package = package_install(python)
    if package is not None and package.copy is not None:
        return str(package.python), str(package.root / BOOTSTRAP)
    current, own = current_runtime(), Path(bootstrap).parent
    if current is None or runtime_of(python) is None:
        return python, bootstrap
    if not Path(python).is_relative_to(own):
        return python, bootstrap
    return str(current / Path(python).relative_to(own)), str(current / BOOTSTRAP)


def bring_python(package: PackageInstall, tree: Path) -> None:
    """Put a copy of the Python of ``package`` beside the release unpacked in ``tree``."""
    shutil.copytree(package.root / PYTHON, tree / PYTHON, symlinks=True)
    mark_copy(package, tree)


def is_whole_copy(tree: Path) -> bool:
    """Whether ``tree`` has a release and the Python it runs on."""
    return site_packages_dir(tree).is_dir() and python_for(tree).is_relative_to(tree)


def older_copies() -> list[Path]:
    """The folders of versions of the package that this process does not run from."""
    package, root = package_install(), package_releases_dir()
    if package is None or package.copy is None or not root.is_dir():
        return []
    own = package.copy.resolve()
    return sorted(one for one in root.iterdir() if one.resolve() != own)


__all__ = [
    "BOOTSTRAP",
    "bring_python",
    "current_runtime",
    "is_whole_copy",
    "is_replaced",
    "make_current",
    "next_runtime",
    "older_copies",
    "older_runtimes",
    "runtime_of",
]
