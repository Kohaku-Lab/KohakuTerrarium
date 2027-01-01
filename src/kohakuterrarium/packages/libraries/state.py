"""What KT remembers of the Python libraries of packages, in ``package-deps/state.json``:
where they lay when all were there, and the packages whose user wants none."""

from pathlib import Path

from kohakuterrarium import __version__
from kohakuterrarium.launcher.migration import is_launcher_install
from kohakuterrarium.launcher.package_install import package_install
from kohakuterrarium.launcher.paths import package_deps_prefix, scheme_site_dirs
from kohakuterrarium.utils.file.atomic import read_json, write_json
from kohakuterrarium.utils.platform.mobile_sandbox import is_mobile_profile


def brings_python() -> bool:
    """Whether this KT comes with its own Python, in which nobody else installs."""
    if is_mobile_profile():
        return False
    return package_install() is not None or is_launcher_install()


def is_wanting() -> bool:
    """Whether the libraries have not been looked at since KT or its Python changed."""
    return brings_python() and _read().get("looked", {}).get(_python()) != _here()


def found_all() -> None:
    """Remember that nothing is missing where the libraries lie now."""
    state = _read()
    _write({**state, "looked": {**state.get("looked", {}), _python(): _here()}})


def follow(pkg_dir: Path, *, wanted: bool) -> None:
    """Remember whether the libraries of the package in ``pkg_dir`` are wanted, which
    makes every Python look again."""
    if not brings_python():
        return
    folder = str(pkg_dir.resolve())
    unwanted = left_out() - {folder}
    if not wanted:
        unwanted.add(folder)
    _write({"left_out": sorted(unwanted)})


def left_out() -> set[str]:
    """The folders of the packages whose libraries are not wanted."""
    return set(_read().get("left_out", []))


def state_file() -> Path:
    return package_deps_prefix().parent / "state.json"


def _python() -> str:
    return package_deps_prefix().name


def _here() -> list:
    """This KT and the folders with libraries, as they are now."""
    folders = [*scheme_site_dirs(), *scheme_site_dirs(package_deps_prefix())]
    return [__version__, *([str(folder), _changed_at(folder)] for folder in folders)]


def _changed_at(folder: Path) -> int:
    try:
        return folder.stat().st_mtime_ns
    except OSError:
        return 0


def _read() -> dict:
    said = read_json(state_file())
    return said if isinstance(said, dict) else {}


def _write(state: dict) -> None:
    write_json(state_file(), state)


__all__ = [
    "brings_python",
    "follow",
    "found_all",
    "is_wanting",
    "left_out",
    "state_file",
]
