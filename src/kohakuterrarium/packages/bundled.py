"""Packages that ship inside a build, installed from there without a network.

A build puts them into ``bundled_packages/`` (``scripts/bundle_packages.py``); a
source checkout has none.
"""

import hashlib
import json
import shutil
import uuid
from pathlib import Path

from kohakuterrarium.errors import PackageError
from kohakuterrarium.packages.locations import _packages_dir, get_package_root
from kohakuterrarium.packages.manifest import _install_python_deps, _validate_package
from kohakuterrarium.utils.deferred import deferred

_read_install_info = deferred("kohakuterrarium.packages.install:_read_install_info")
_write_install_info = deferred("kohakuterrarium.packages.install:_write_install_info")

INFO_NAME = ".kt_install_info.json"
BUNDLE = Path(__file__).resolve().parents[1] / "bundled_packages"


def bundled(name: str) -> Path | None:
    """The copy of package ``name`` inside this build."""
    root = BUNDLE / name
    return root if (root / "kohaku.yaml").is_file() else None


def ensure_bundled(name: str) -> bool:
    """Install ``name`` from this build unless it is installed.

    The install counts as one from the marketplace, so updating it works as
    usual. Returns whether the package is installed afterwards.
    """
    if get_package_root(name) is not None:
        return True
    source = bundled(name)
    if source is None:
        return False
    target = _packages_dir() / name
    staging = target.parent / f"{name}.tmp-{uuid.uuid4().hex[:8]}"
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        shutil.copytree(source, staging)
        _validate_package(staging, name)
        _write_install_info(staging, **_origin(name), brought=_fingerprint(staging))
        staging.rename(target)
    except OSError as error:
        shutil.rmtree(staging, ignore_errors=True)
        if get_package_root(name) is not None:
            return True
        raise PackageError(f"Could not install {name}: {error}") from error
    _install_python_deps(target)
    return True


def is_as_brought(name: str) -> bool:
    """Whether ``name`` came with a build and nobody changed or replaced it. Reads its files."""
    root = get_package_root(name)
    brought = ((_read_install_info(root) or {}) if root else {}).get("brought")
    return bool(brought) and brought == _fingerprint(root)


def _fingerprint(root: Path) -> str:
    """Names and contents of the files of a package, without what running it leaves there."""
    found = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        inside = path.relative_to(root)
        if path.name == INFO_NAME or "__pycache__" in inside.parts:
            continue
        if path.is_file():
            content = hashlib.sha256(path.read_bytes()).hexdigest()
            found.update(f"{inside.as_posix()}\n{content}\n".encode())
    return found.hexdigest()


def _origin(name: str) -> dict[str, str | None]:
    index = json.loads((BUNDLE / "index.json").read_text(encoding="utf-8"))
    pin = index[name]
    return {
        "source": pin["repository"],
        "ref": pin["commit"],
        "spec": f"@{name}",
        "version": pin["version"],
    }


__all__ = ["bundled", "ensure_bundled", "is_as_brought"]
