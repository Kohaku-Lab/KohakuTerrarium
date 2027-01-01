"""Low-level package-location helpers shared by package modules.

This module intentionally contains only constants and filesystem lookup
primitives. Higher-level package management (:mod:`.install`,
:mod:`.walk`) and manifest-slot resolvers (:mod:`.slots`) all depend on
it, avoiding a cycle between those public modules.
"""

import json
import os
import re
from functools import lru_cache
from pathlib import Path

import yaml

from kohakuterrarium.packages.fingerprint import INFO_NAME
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.atomic import patiently, read_all, write_atomic
from kohakuterrarium.utils.file.look import once
from kohakuterrarium.utils.file.path import is_link
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.moved import now_at

logger = get_logger(__name__)

# Override hook — tests and embedders may set this (directly or via
# ``monkeypatch.setattr``) to pin the packages directory.  When left at
# its default, :func:`packages_dir` resolves fresh from ``config_dir()``
# so ``KT_CONFIG_DIR`` re-homing applies to packages too.
PACKAGES_DIR = Path.home() / ".kohakuterrarium" / "packages"
_DEFAULT_PACKAGES_DIR = PACKAGES_DIR
LINK_SUFFIX = ".link"
# The packages inside this build (``scripts/bundle_packages.py``); a checkout has none.
BUNDLE = Path(__file__).resolve().parents[1] / "bundled_packages"

# Links whose missing folder is in the log already.
_told_missing: set[tuple[str, str]] = set()

# The local project is the package with the empty name (``@/sub/path``); None derives its dir.
PROJECT_DIR: Path | None = None
LOCAL_PROJECT_NAME = ""
_PROJECT_MANIFEST = (
    "name: local\n"
    "version: 0.1.0\n"
    "description: Your local KohakuTerrarium project. Reference it as @/...\n"
)


def packages_dir() -> Path:
    """Return the active packages directory.

    Resolution order:

    1. A monkeypatched / reassigned :data:`PACKAGES_DIR` (the documented
       test hook) wins.
    2. Otherwise ``config_dir() / "packages"`` — which honours the
       ``KT_CONFIG_DIR`` environment variable and falls back to
       ``~/.kohakuterrarium/packages``.

    The directory is NOT created here — read paths check existence,
    install paths ``mkdir`` it themselves.
    """
    current = PACKAGES_DIR
    if current != _DEFAULT_PACKAGES_DIR:
        # Legacy callers may assign a str — coerce.
        return current if isinstance(current, Path) else Path(current)
    return config_dir() / "packages"


# Internal alias kept for the package-local modules that predate the
# public name.
_packages_dir = packages_dir


def bundled_pins() -> dict[str, dict[str, str]]:
    """Version and origin of each package inside this build, by its name (blocking)."""
    try:
        pins = json.loads(read_all(BUNDLE / "index.json", encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return pins if isinstance(pins, dict) else {}


def replaced_copy(name: str) -> Path:
    """Where the copy of package ``name`` lies whose place a build's newer one took."""
    return packages_dir().parent / "packages-before" / name


def away_mark(name: str) -> Path:
    """The file that says KT took ``name`` out for an older KT, which cannot read it."""
    return packages_dir().parent / "packages-before" / f"{name}.away"


def differs_from_build() -> bool:
    """Whether a package that a build brought is not of this build's version: a quick look
    at the records, for every start of KT (blocking)."""
    for name, pin in bundled_pins().items():
        if away_mark(name).exists():
            return True
        try:
            text = read_all(packages_dir() / name / INFO_NAME, encoding="utf-8")
            record = json.loads(text)
        except (OSError, ValueError):
            continue
        if record.get("brought") and record.get("version") != pin.get("version"):
            return True
    return False


def project_dir() -> Path:
    """Return the local project's directory (it may not exist yet).

    A set :data:`PROJECT_DIR` wins. Otherwise it sits beside the packages
    directory, so a pinned PACKAGES_DIR (tests, embedders) pins it too, and
    the default is ``config_dir() / "project"``.
    """
    if PROJECT_DIR is not None:
        return Path(PROJECT_DIR)
    return packages_dir().parent / "project"


def ensure_local_project(root: Path | None = None) -> Path:
    """Create a project (folders and a minimal ``kohaku.yaml``) if missing; return its root.

    Without ``root`` it is the local project.
    """
    root = root or project_dir()
    for sub in ("creatures", "terrariums", "modules"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    manifest = root / "kohaku.yaml"
    if not manifest.exists() and not (root / "kohaku.yml").exists():
        manifest.write_text(_PROJECT_MANIFEST, encoding="utf-8")
    return root.resolve()


def is_local_project(name: str) -> bool:
    """True for the local project's (empty) package name."""
    return name.strip() == LOCAL_PROJECT_NAME


def shown_name(name: str) -> str:
    """What a list for people calls the package ``name``."""
    return "Local project" if is_local_project(name) else name


def _link_target(name: str) -> str | None:
    link_file = _packages_dir() / f"{name}{LINK_SUFFIX}"
    if not link_file.exists():
        return None
    return read_all(link_file, encoding="utf-8").strip() or None


def read_link(name: str) -> Path | None:
    """The folder a package is a link to; None without a link or without the folder."""
    saved = _link_target(name)
    if saved is None:
        return None
    target = Path(saved)
    if target.is_dir() or (target := Path(now_at(saved))).is_dir():
        return target
    if (name, saved) not in _told_missing:
        _told_missing.add((name, saved))
        logger.warning("Link target missing", package=name, target=saved)
    return None


def missing_link(name: str) -> str | None:
    """The folder that package ``name`` is a link to when it is not there."""
    if not is_package_name(name) or read_link(name) is not None:
        return None
    saved = _link_target(name)
    return now_at(saved) if saved else saved


def missing_links() -> dict[str, str]:
    """The linked packages whose folder is not there, each with that folder."""
    names = sorted(file.stem for file in _packages_dir().glob(f"*{LINK_SUFFIX}"))
    return {name: folder for name in names if (folder := missing_link(name))}


def linked_folders() -> list[Path]:
    """The folders of packages that are installed as a link."""
    names = (file.stem for file in _packages_dir().glob(f"*{LINK_SUFFIX}"))
    return [target for name in names if (target := read_link(name)) is not None]


def linked_folder(name: str) -> Path | None:
    """The folder of an installed package that is used where it is; None for one whose
    files lie in the packages folder."""
    if not is_package_name(name) or not (name := installed_name(name) or ""):
        return None
    if folder := read_link(name):
        return folder
    entry = _packages_dir() / name
    return entry.resolve() if is_link(entry) and entry.is_dir() else None


def write_link(name: str, target: Path) -> None:
    """Write a package ``.link`` pointer file."""
    link_file = _packages_dir() / f"{name}{LINK_SUFFIX}"
    write_atomic(link_file, str(target.resolve()).encode("utf-8"))


def remove_link(name: str) -> bool:
    """Remove a package ``.link`` pointer file if it exists."""
    link_file = _packages_dir() / f"{name}{LINK_SUFFIX}"
    if link_file.exists():
        patiently(link_file.unlink)
        return True
    return False


def is_package_name(name: str) -> bool:
    """Whether ``name`` can be that of an installed package: no path, ``.`` or ``..``."""
    # Windows leaves out dots and spaces at the end of a name.
    return bool(name.strip(". ")) and not re.search(r"[/\\:]", name)


_NEW_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


def checked_new_name(name: str) -> str:
    """``name`` for a package that is made now; ValueError when it is none."""
    if not _NEW_NAME.match(name):
        raise ValueError(f"invalid package name {name!r} (use a-z, 0-9, - and _)")
    return name


def is_entry(name: str) -> bool:
    """Whether ``name`` is something that lies in the packages folder, or a link there.

    A path, ``.`` and ``..`` name no package.
    """
    folder = _packages_dir()
    if not folder.is_dir():
        return False
    named = {os.path.normcase(name), os.path.normcase(f"{name}{LINK_SUFFIX}")}
    return any(os.path.normcase(entry) in named for entry in os.listdir(folder))


# An install, an update or a removal that is on its way, or could not finish.
_LEFTOVER = re.compile(r"\.(?:tmp|bak|gone)-[0-9a-f]{8}$")


def is_leftover(entry: str) -> bool:
    """Whether what lies in the packages folder as ``entry`` is no installed package."""
    return bool(_LEFTOVER.search(entry))


@lru_cache(maxsize=256)
def _named_by(manifest: Path, _changed: int) -> str:
    try:
        said = yaml.safe_load(read_all(manifest, encoding="utf-8"))
    except (OSError, ValueError, yaml.YAMLError):
        return ""
    return str(said.get("name") or "") if isinstance(said, dict) else ""


def _own_name(root: Path) -> str:
    """The name in the manifest of the package at ``root``."""
    for file in (root / "kohaku.yaml", root / "kohaku.yml"):
        try:
            return _named_by(file, file.stat().st_mtime_ns)
        except OSError:
            continue
    return ""


def installed_name(name: str) -> str:
    """The name under which package ``name`` is installed; empty when it is not.

    One installed under another name, that of its repository for example, is found by the
    name its manifest gives it, which is what it calls itself in its own references.
    """
    if is_entry(name):
        return name
    folder = _packages_dir()
    if not is_package_name(name) or not folder.is_dir():
        return ""
    for entry in sorted(folder.iterdir()):
        if entry.suffix == LINK_SUFFIX:
            called, root = entry.stem, read_link(entry.stem)
        elif entry.is_dir() and not is_leftover(entry.name):
            called, root = entry.name, entry
        else:
            continue
        if root is not None and _own_name(root) == name:
            return called
    return ""


def get_package_root(name: str) -> Path | None:
    """Get the real root directory of an installed package.

    Checks, in order:

    0. The empty name is the local project (``None`` until it exists).
    1. ``.link`` pointer file for editable installs.
    2. Direct directory under :data:`PACKAGES_DIR`.
    3. Legacy symlink under :data:`PACKAGES_DIR`.
    4. The package whose manifest has that name (:func:`installed_name`).

    What is no name of a package, such as a path, has no root.
    """
    return once(("package root", name), lambda: _package_root(name))


def _package_root(name: str) -> Path | None:
    if is_local_project(name):
        root = project_dir()
        return root.resolve() if root.is_dir() else None
    if not is_package_name(name):
        return None

    link_target = read_link(name)
    if link_target is not None:
        return link_target

    pkg_dir = _packages_dir() / name
    if pkg_dir.is_dir():
        return pkg_dir.resolve()

    if pkg_dir.is_symlink():
        real = pkg_dir.resolve()
        if real.is_dir():
            return real

    # A link without its folder is that package all the same.
    if _link_target(name) is None and (other := installed_name(name)):
        return get_package_root(other) if other != name else None
    return None


def get_package_path(name: str) -> Path | None:
    """Get the path to an installed package."""
    return get_package_root(name)


def find_package_root_for_path(path: Path | None) -> Path | None:
    """Walk up from ``path`` until a directory containing a manifest is found.

    Returns the first ancestor directory that contains ``kohaku.yaml`` (or
    ``kohaku.yml``), or ``None`` if no such ancestor exists. Used to resolve
    package-level defaults for a creature whose config lives in
    ``<pkg_root>/creatures/<name>/``.
    """
    if path is None:
        return None
    return once(("package around", str(path)), lambda: _package_around(path))


def _package_around(path: Path) -> Path | None:
    try:
        current = path.resolve()
    except OSError:
        return None
    # Start from path if it's a directory, else from its parent.
    if current.is_file():
        current = current.parent
    for _ in range(20):  # safety bound against pathological paths
        if (current / "kohaku.yaml").exists() or (current / "kohaku.yml").exists():
            return current
        parent = current.parent
        if parent == current:
            return None
        current = parent
    return None
