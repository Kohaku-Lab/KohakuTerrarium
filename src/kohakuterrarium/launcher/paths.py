"""Resolve launcher settings, runtime, release, and bundle paths.

Helpers are side-effect free and derive their results at call time so tests and
embedded hosts can redirect configuration through ``KT_CONFIG_DIR``. Briefcase
bundle probing returns the first candidate containing a release archive.
"""

import os
import sys
import sysconfig
from pathlib import Path


def config_home() -> Path:
    """Return the shared launcher and framework configuration directory."""
    env = os.environ.get("KT_CONFIG_DIR")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".kohakuterrarium"


def runtime_dir() -> Path:
    """Return the directory containing managed releases and launcher state.

    A terminal install uses the one it lies in, whoever runs it and with whatever
    configuration directory.
    """
    match Path(os.environ.get("KT_BOOTSTRAP_DIR", "")).parts:
        case (*above, "runtime", "terminal", "bootstrap") | (
            *above,
            "runtime",
            "terminal",
            _,
            "bootstrap",
        ):
            return Path(*above, "runtime")
    return config_home() / "runtime"


def terminal_dir() -> Path:
    """What the one-line installers and the setup program for the terminal put here: the
    ``runtimes``; release trees are shared with the desktop app.
    """
    return runtime_dir() / "terminal"


def versions_dir() -> Path:
    """Return the parent directory for side-by-side release trees."""
    return runtime_dir() / "versions"


def version_dir(name: str) -> Path:
    """Tree for a specific version (e.g. ``"1.5.1"`` or ``"1.5.2.partial"``)."""
    return versions_dir() / name


def package_releases_dir() -> Path:
    """Where a system package that brings its release packed unpacks it, with a copy of
    its Python, apart from the releases the launcher installs and updates."""
    return runtime_dir() / "package"


def active_pointer_path() -> Path:
    """Pointer file resolved by the bootloader on every launch."""
    return runtime_dir() / "active"


def left_pointer_path() -> Path:
    """The file that names the release the user went back from."""
    return runtime_dir() / "left"


def manifest_cache_dir() -> Path:
    """Where last-fetched channel manifests + ETag metadata live."""
    return runtime_dir() / "manifest-cache"


def settings_path() -> Path:
    """Path to the ``app-settings.json`` file."""
    return config_home() / "app-settings.json"


def lock_path() -> Path:
    """Path to the update-flock file."""
    return runtime_dir() / ".update.lock"


def legacy_venv_dir() -> Path:
    """Return the obsolete managed-venv path used for migration cleanup."""
    return runtime_dir() / "venv"


def package_deps_prefix() -> Path:
    """Return the prefix holding package Python dependencies for this ABI."""
    abi = f"cp{sys.version_info.major}{sys.version_info.minor}"
    return runtime_dir() / "package-deps" / abi


_HOME_KEYS = (
    "installed_base",
    "base",
    "installed_platbase",
    "platbase",
    "prefix",
    "exec_prefix",
)


def scheme_site_dirs(prefix: Path | None = None) -> list[Path]:
    """Return the unique purelib/platlib dirs pip uses for ``--prefix``, or the defaults."""
    scheme = sysconfig.get_preferred_scheme("prefix")
    if scheme == "osx_framework_library":
        scheme = "posix_prefix"
    vars_ = {key: str(prefix) for key in _HOME_KEYS} if prefix is not None else None
    paths = sysconfig.get_paths(scheme, vars=vars_)
    return list(dict.fromkeys([Path(paths["purelib"]), Path(paths["platlib"])]))


def _candidate_bundled_release_dirs() -> list[Path]:
    """Return offline-release locations in first-match precedence order.

    Candidates cover the Briefcase application layout, executable-relative
    Windows and legacy macOS layouts, and the repository development layout.
    """
    here = Path(__file__).resolve()
    exe = Path(sys.executable)
    explicit = os.environ.get("KT_BUNDLED_RELEASE_DIR")
    return [
        *([Path(explicit)] if explicit else []),
        here.parent.parent.parent / "bundled-release",
        exe.parent / "bundled-release",
        exe.parent.parent / "bundled-release",
        here.parents[3] / "bundled-release",
    ]


RELEASE_ARCHIVE_SUFFIXES = (".tar.zst", ".tar.gz", ".tgz", ".tzst", ".tar")


def _has_release_tarball(path: Path) -> bool:
    """Return whether a directory contains a framework release archive."""
    if not path.is_dir():
        return False
    return any(
        p.name.endswith(RELEASE_ARCHIVE_SUFFIXES)
        for p in path.glob("kohakuterrarium-*.tar.*")
    )


def bundled_release_dir() -> Path | None:
    """Return the first valid bundled-release directory, if one exists."""
    for candidate in _candidate_bundled_release_dirs():
        if _has_release_tarball(candidate):
            return candidate
    return None


def site_packages_dir(version_root: Path) -> Path:
    """Return the release's flat site-packages directory used at handoff."""
    return version_root / "site-packages"


def manifest_path(version_root: Path) -> Path:
    """The ``manifest.json`` describing the version (version / abi / sha)."""
    return version_root / "manifest.json"


def python_for(version_root: Path) -> Path:
    """The interpreter a release runs on: its own where it has one, as in the copy of a
    package, else the one of this process."""
    own = version_root / "python" / "bin" / "python3"
    return own if own.is_file() else Path(sys.executable)


__all__ = [
    "config_home",
    "terminal_dir",
    "runtime_dir",
    "versions_dir",
    "version_dir",
    "package_releases_dir",
    "active_pointer_path",
    "left_pointer_path",
    "manifest_cache_dir",
    "settings_path",
    "lock_path",
    "legacy_venv_dir",
    "package_deps_prefix",
    "scheme_site_dirs",
    "bundled_release_dir",
    "RELEASE_ARCHIVE_SUFFIXES",
    "_candidate_bundled_release_dirs",
    "_has_release_tarball",
    "site_packages_dir",
    "manifest_path",
    "python_for",
]
