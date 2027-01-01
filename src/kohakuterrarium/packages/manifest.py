"""Manifest IO + validation + dependency installation helpers."""

import importlib.metadata
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from kohakuterrarium import __version__
from kohakuterrarium.errors import ConfigError, PackageError
from kohakuterrarium.launcher.migration import is_launcher_install
from kohakuterrarium.launcher.outside.told import says_status
from kohakuterrarium.launcher.paths import config_home, package_deps_prefix
from kohakuterrarium.packages.libraries.fitting import check_fitting, kept_ranges
from kohakuterrarium.packages.libraries.missing import (
    distribution_of,
    listed_in,
    wanted,
)
from kohakuterrarium.packages.libraries.newest import may_be_newer, own_limits
from kohakuterrarium.packages.libraries.place import see_new_libraries
from kohakuterrarium.packages.libraries.state import follow, left_out
from kohakuterrarium.packages.locations import find_package_root_for_path
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.look import stat_of
from kohakuterrarium.utils.file.parsed import ParsedFile
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.outside.refused import refusal_by, unreached
from kohakuterrarium.utils.platform.mobile_sandbox import is_mobile_profile
from kohakuterrarium.utils.process.interpreter import (
    own_code,
    own_module,
    python_command,
)
from kohakuterrarium.utils.secrets import hide_logins
from kohakuterrarium.utils.wording.config_values import A_MAPPING, parsed, wrong_kind
from kohakuterrarium.utils.wording.near_words import close_to

pip_is_set = deferred("kohakuterrarium.utils.outside.running:pip_is_set")
run_installer = deferred("kohakuterrarium.utils.outside.index:run_installer")
own_index = deferred("kohakuterrarium.utils.outside.index:own_index")
asks_no_index = deferred("kohakuterrarium.utils.outside.index:asks_no_index")
names_no_answer = deferred("kohakuterrarium.utils.outside.index:names_no_answer")
found_none = deferred("kohakuterrarium.utils.outside.index:found_none")
way_to = deferred("kohakuterrarium.utils.outside.running:way_to")

package_install = deferred("kohakuterrarium.launcher.package_install:package_install")

logger = get_logger(__name__)

_PIP_LOCK = threading.Lock()


def _force_rmtree(path: Path) -> None:
    """Remove a directory tree, handling read-only files (e.g. .git on Windows)."""

    def _on_error(_func, fpath, _exc_info):
        os.chmod(fpath, stat.S_IWRITE)
        os.unlink(fpath)

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_on_error)
    else:
        shutil.rmtree(path, onerror=_on_error)


@lru_cache(maxsize=512)
def _manifest_at(path: str) -> ParsedFile:
    return ParsedFile(yaml.safe_load)


def _load_manifest(pkg_dir: Path) -> dict:
    """Load kohaku.yaml manifest from a package directory.

    Raises PackageError for one that cannot be read.
    """
    manifest_file = pkg_dir / "kohaku.yaml"
    if stat_of(manifest_file) is None:
        manifest_file = pkg_dir / "kohaku.yml"
    if stat_of(manifest_file) is None:
        return {"name": pkg_dir.name}

    try:
        manifest = parsed(
            "YAML", lambda: _manifest_at(str(manifest_file)).read(manifest_file)
        )
    except ConfigError as error:
        raise PackageError(f"{manifest_file}: {error}") from error
    if manifest is None:
        return {}
    if not isinstance(manifest, dict):
        raise PackageError(
            f"{manifest_file}: {wrong_kind('the file', manifest, A_MAPPING)}"
        )
    return manifest


# The parts that a manifest lists, and what it says about the package itself.
_PARTS = (
    *("creatures", "terrariums", "tools", "plugins", "subagents", "io", "triggers"),
    "skills",
    *("commands", "user_commands", "prompts", "templates", "llm_presets"),
    *(
        "llm_backends",
        "chat_apps",
        "voice_services",
        "stickers",
        "drive_registrations",
        "framework_hints",
        "ui",
    ),
)
_ABOUT = (
    *("name", "version", "description", "description_i18n", "framework"),
    "python_dependencies",
    *("author", "authors", "license", "homepage", "repository", "tags", "packages"),
)


# A reference to the local project, in quotes: YAML has no word that begins with ``@``.
_OF_THE_PROJECT = re.compile(r"""["']@/\w""")


def _uses_the_project(pkg_dir: Path) -> list[str]:
    """The configs of the package that name parts of the user's own project."""
    configs = [
        *sorted(pkg_dir.glob("creatures/*/config.y*ml")),
        *sorted(pkg_dir.glob("terrariums/*/terrarium.y*ml")),
    ]
    return [
        config.relative_to(pkg_dir).as_posix()
        for config in configs
        if _OF_THE_PROJECT.search(config.read_text("utf-8", errors="replace"))
    ]


def manifest_notes(pkg_dir: Path) -> list[str]:
    """What the package in ``pkg_dir`` says in vain: keys with a slip, nothing to use, or
    parts that only the computer it was made on has."""
    manifest = _load_manifest(pkg_dir)
    known = (*_PARTS, *_ABOUT)
    notes = [
        f"`{key}` in kohaku.yaml is a key KT does not know; did you mean `{meant}`?"
        for key in manifest
        if (meant := close_to(key, known))
    ]
    folders = any((pkg_dir / kind).is_dir() for kind in ("creatures", "terrariums"))
    if not folders and not any(manifest.get(part) for part in _PARTS):
        notes.append(
            f"KT finds nothing to use in {pkg_dir}: a package has a kohaku.yaml that "
            "lists its tools and plugins, or a folder creatures/ or terrariums/"
        )
    notes += [
        f"{file} names the user's own project (`@/…`), which is not there on another "
        "computer; Studio → Make a package writes one that works anywhere"
        for file in _uses_the_project(pkg_dir)
    ]
    return notes


def _validate_package(pkg_dir: Path, name: str) -> None:
    """Log what :func:`manifest_notes` finds."""
    for note in manifest_notes(pkg_dir):
        logger.warning(note, package=name)


DEP_POLICIES = ("auto", "never")


NO_PIP = "No module named pip"

# Where pip gets libraries, unless its own settings name a mirror.
INDEX = "https://pypi.org/simple/pip/"

DEPS_MISSING = "The package files are installed but its Python dependencies are not."


def _stderr_of(error: subprocess.CalledProcessError) -> str:
    return hide_logins((error.stderr or b"").decode(errors="replace"))


def _install_without_pip(python: list[str], args: list[str]) -> None:
    """Install ``args`` into an interpreter that has no pip.

    Uses ``uv pip`` when uv is on PATH and the interpreter is addressable by one
    path; otherwise bootstraps pip with ``ensurepip`` and retries.
    """
    uv = shutil.which("uv")
    if uv and len(python) == 1:
        run_installer([uv, "pip", "install", "--python", python[0], *args], uv=True)
        return
    try:
        run_installer([*python, *own_module("ensurepip", "--default-pip")])
    except subprocess.CalledProcessError as e:
        raise PackageError(
            "This Python has no pip and could not bootstrap one "
            f"({_stderr_of(e)[-200:].strip()}). Install uv or use an "
            "environment that includes pip."
        ) from e
    run_installer([*python, *own_module("pip", "install", *args)])


_ENV_PROBE = """
import importlib.util, json, pathlib, sys, sysconfig


def _dirs(prefix=None):
    keys = (
        "installed_base",
        "base",
        "installed_platbase",
        "platbase",
        "prefix",
        "exec_prefix",
    )
    scheme = sysconfig.get_preferred_scheme("prefix")
    if scheme == "osx_framework_library":
        scheme = "posix_prefix"
    vars_ = {key: prefix for key in keys} if prefix else None
    paths = sysconfig.get_paths(scheme, vars=vars_)
    out = []
    for key in ("purelib", "platlib"):
        if paths[key] not in out:
            out.append(paths[key])
    return out


prefix = sys.argv[1] if len(sys.argv) > 1 else ""
spec = importlib.util.find_spec("kohakuterrarium")
origin = pathlib.Path(spec.origin).resolve() if spec and spec.origin else None
print(
    json.dumps(
        {
            "site_dirs": _dirs(),
            "prefix": prefix,
            "deps_dirs": _dirs(prefix),
            "release_site": str(origin.parents[1]) if origin is not None else "",
        }
    )
)
"""


@dataclass
class _InstallTarget:
    """Redirected package-dependency install: the prefix and its constraint pins."""

    prefix: str
    constraints: list[str]


def _probe_writable(path: Path, *, create: bool) -> bool:
    """Return whether a probe file can be created in ``path`` (ACL-accurate on Windows)."""
    if create:
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError:
            return False
    else:
        while not path.exists() and path.parent != path:
            path = path.parent
    try:
        fd, name = tempfile.mkstemp(dir=path)
    except OSError:
        return False
    os.close(fd)
    os.unlink(name)
    return True


def _inside_macos_app(path: Path) -> bool:
    """Return whether ``path`` lies in a macOS app: updates replace it, its files are signed."""
    return any(part.suffix == ".app" for part in (path, *path.parents))


def _probe_environment(python: list[str]) -> dict:
    """Inspect the interpreter that runs pip: its site dirs, deps dirs and release site."""
    try:
        completed = subprocess.run(
            [*python, *own_code(_ENV_PROBE, str(package_deps_prefix()))],
            check=True,
            capture_output=True,
            cwd=tempfile.gettempdir(),
        )
    except subprocess.CalledProcessError as exc:
        raise PackageError(
            "Could not inspect the Python environment for dependency installation: "
            f"{_stderr_of(exc)[-300:].strip()}"
        ) from exc
    try:
        payload = json.loads((completed.stdout or b"").decode(errors="replace"))
    except ValueError as exc:
        raise PackageError(
            "Could not inspect the Python environment for dependency installation."
        ) from exc
    if not isinstance(payload, dict):
        raise PackageError(
            "Could not inspect the Python environment for dependency installation."
        )
    return payload


def _release_constraints(release_site: Path) -> list[str]:
    """Return ``name==version`` pins for every distribution the release ships."""
    seen: set[str] = set()
    lines: list[str] = []
    for dist in importlib.metadata.distributions(path=[str(release_site)]):
        name, version = dist.metadata.get("Name"), dist.metadata.get("Version")
        if not name or not version:
            continue
        key = re.sub(r"[-_.]+", "-", name).lower()
        if key not in seen:
            seen.add(key)
            lines.append(f"{name}=={version}")
    return lines


def _redirected_install_target(python: list[str], what: str) -> _InstallTarget | None:
    """Return the private-prefix plan when a shipped release's site must not be written."""
    owned = package_install() is not None
    if not owned and not is_launcher_install():
        return None
    env = _probe_environment(python)
    site_dirs = [Path(p) for p in env.get("site_dirs") or []]
    # an update by a package manager replaces the folder, also where the user may write to it
    if (
        not owned
        and site_dirs
        and all(
            not _inside_macos_app(d) and _probe_writable(d, create=False)
            for d in site_dirs
        )
    ):
        return None
    deps_dirs = [Path(p) for p in env.get("deps_dirs") or []]
    if not deps_dirs or not all(_probe_writable(d, create=True) for d in deps_dirs):
        raise PackageError(
            f"Cannot install Python dependencies ({what}): the interpreter's site-packages "
            f"({', '.join(str(d) for d in site_dirs) or 'unknown'}) is not writable or is part of KohakuTerrarium, and "
            "KohakuTerrarium's package dependency directory "
            f"({', '.join(str(d) for d in deps_dirs) or 'unknown'}) cannot be written "
            f"either. Make {config_home()} writable and try again."
        )
    release_site = (env.get("release_site") or "").strip()
    if not release_site:
        raise PackageError(
            f"Cannot install Python dependencies ({what}): could not locate the active "
            f"KohakuTerrarium release to keep its bundled libraries intact. {DEPS_MISSING}"
        )
    return _InstallTarget(
        prefix=str(env.get("prefix") or package_deps_prefix()),
        constraints=_release_constraints(Path(release_site)),
    )


# What pip says of each try.
_BROKEN_BY = re.compile(r"connection broken by '(.*'.*)': ")
_ADDRESS = re.compile(r"https?://[^\s'\"<>)]+")


def _short(stderr: str) -> str:
    """Why pip or uv gave up, without what they say about themselves."""
    lines = [line.rstrip() for line in stderr.splitlines() if line.strip()]
    errors = [line for line in lines if line.startswith("ERROR:")]
    if not errors:
        start = next((i for i, line in enumerate(lines) if "\u00d7" in line), 0)
        errors = lines[start:]
    return "\n".join(errors)[-500:]


def _not_reached(stderr: str) -> str:
    """The refusal in what pip or uv wrote when it did not get to an index."""
    lines = [one for one in stderr.splitlines() if names_no_answer(one)]
    refused = [one for one in stderr.splitlines() if says_status(one, 403)]
    if not lines and not refused and not found_none(stderr):
        return ""
    named = _ADDRESS.search("\n".join([*lines, *refused]))
    if not named and asks_no_index():
        return ""
    address = named[0] if named else own_index() or INDEX
    if not pip_is_set("proxy") and (way := way_to(address)):
        return refusal_by(way).plain()
    if not lines:
        return ""
    said = _BROKEN_BY.search(lines[-1])
    return unreached(said[1] if said else lines[-1].strip(), address).plain()


def _conflict_detail(stderr: str) -> str:
    marker = "The conflict is caused by"
    index = stderr.find(marker)
    detail = stderr[index:] if index != -1 else stderr
    return detail.strip()[-1500:]


def _dependency_conflict_error(what: str, stderr: str) -> PackageError:
    return PackageError(
        f"Dependency install failed ({what}): it needs a different version of a "
        f"library that KohakuTerrarium {__version__} ships, and replacing a bundled "
        f"library would break the app. {DEPS_MISSING} Update KohakuTerrarium, "
        "or use a package version that works with the bundled libraries.\n"
        f"pip: {_conflict_detail(stderr)}"
    )


def _run_pip(python: list[str], args: list[str]) -> None:
    """Run pip for ``args``, falling back to uv or a bootstrapped pip without pip."""
    try:
        run_installer([*python, *own_module("pip", "install", *args)])
    except subprocess.CalledProcessError as e:
        if NO_PIP not in _stderr_of(e):
            raise
        _install_without_pip(python, args)


def _pip_install(args: list[str], *, what: str, kept: Iterable[str] = ()) -> bool:
    """Install ``args`` into the interpreter environment, or a private prefix when redirected.

    In installs of a package manager, and in launcher installs whose interpreter
    site-packages is read-only or part of a macOS app, pip targets KohakuTerrarium's per-ABI
    prefix with the release's own distributions pinned as constraints; elsewhere ``kept``
    are the ranges that KohakuTerrarium needs itself. Returns whether the install was
    redirected.
    """
    python = python_command()
    target = _redirected_install_target(python, what)
    with _PIP_LOCK:
        try:
            if target is None:
                _run_pip(python, [*args, *kept])
            else:
                with tempfile.TemporaryDirectory() as tmp:
                    constraints = Path(tmp) / "constraints.txt"
                    constraints.write_text(
                        "\n".join(target.constraints) + "\n", encoding="utf-8"
                    )
                    _run_pip(
                        python,
                        ["--prefix", target.prefix, "-c", str(constraints), *args],
                    )
        except subprocess.CalledProcessError as e:
            stderr = _stderr_of(e)
            if target is not None and (
                "ResolutionImpossible" in stderr or "No solution found" in stderr
            ):
                raise _dependency_conflict_error(what, stderr) from e
            if refused := _not_reached(stderr):
                raise PackageError(f"{refused}\n{DEPS_MISSING}") from e
            raise PackageError(
                f"Dependency install failed ({what}). The package files are "
                f"installed but its Python dependencies are not — install them "
                f"manually or re-run with the issue fixed.\npip stderr: {_short(stderr)}"
            ) from e
    return target is not None


def named_libraries(pkg_dir: Path) -> list[str]:
    """What the package in ``pkg_dir`` asks pip for, one requirement or pip option each."""
    declared = _load_manifest(pkg_dir).get("python_dependencies") or []
    return [*map(str, declared), *listed_in(pkg_dir / "requirements.txt")]


def _install_python_deps(pkg_dir: Path, *, deps: str = "auto") -> None:
    """Install a package's declared Python dependencies.

    Args:
        pkg_dir: Package root holding ``kohaku.yaml`` / ``requirements.txt``.
        deps: ``"auto"`` installs ``python_dependencies`` + ``requirements.txt``
            into the running interpreter's environment, or — for a launcher
            release whose site-packages is read-only or part of a macOS app —
            into KohakuTerrarium's private per-ABI prefix, constrained to the
            versions the release ships; ``"never"`` skips dependency installation entirely.

    Raises:
        LibraryVersionError: this KT can never have one of the libraries.
        PackageError: ``deps`` is not a known policy, pip failed, or a redirected
            install has no writable destination.
    """
    if deps not in DEP_POLICIES:
        raise PackageError(
            f"Unknown deps policy: {deps!r} (expected one of {DEP_POLICIES})"
        )
    manifest = _load_manifest(pkg_dir)
    declared = manifest.get("python_dependencies", [])
    req_file = pkg_dir / "requirements.txt"

    if deps == "never":
        if declared or req_file.exists():
            logger.info(
                "Skipping Python dependency install (deps='never')",
                package=pkg_dir.name,
            )
            follow(pkg_dir, wanted=False)
        return

    needs = named_libraries(pkg_dir)
    check_fitting(str(manifest.get("name") or pkg_dir.name), needs)
    if is_mobile_profile():
        return

    if declared or req_file.exists():
        follow(pkg_dir, wanted=True)
    redirected, kept = False, kept_ranges(needs)
    if declared:
        logger.info("Installing Python dependencies", count=len(declared))
        redirected = (
            _pip_install(
                [*declared], what="python_dependencies in kohaku.yaml", kept=kept
            )
            or redirected
        )

    if req_file.exists():
        redirected = (
            _pip_install(["-r", str(req_file)], what="requirements.txt", kept=kept)
            or redirected
        )

    if redirected:
        see_new_libraries()


def renew_libraries(pkg_dir: Path) -> list[str]:
    """Bring the libraries a package names to the newest version it accepts (blocking).

    Those that KohakuTerrarium needs itself stay as they are. Returns what changed, as
    ``name old → new``. Raises PackageError when pip failed; what was there still works.
    """
    if is_mobile_profile() or str(pkg_dir.resolve()) in left_out():
        return []
    declared = _load_manifest(pkg_dir).get("python_dependencies") or []
    before = may_be_newer(declared, pkg_dir / "requirements.txt")
    if not before:
        return []
    with tempfile.TemporaryDirectory() as tmp:
        limits = Path(tmp) / "limits.txt"
        limits.write_text("\n".join(own_limits()) + "\n", encoding="utf-8")
        _pip_install(
            ["--upgrade", "-c", str(limits), *before], what="newer Python libraries"
        )
    see_new_libraries()
    return [
        f"{need.name} {was} → {now.version}"
        for need, was in zip(wanted(before), before.values())
        if (now := distribution_of(need.name)) and now.version != was
    ]


def package_hints_for(agent_path: Path | None) -> dict[str, str]:
    """The ``framework_hints`` of the package that the creature at ``agent_path`` lies in."""
    return get_package_framework_hints(find_package_root_for_path(agent_path))


def get_package_framework_hints(pkg_root: Path | None) -> dict[str, str]:
    """Read the ``framework_hints:`` block from a package manifest.

    Returns an empty dict if the package has no manifest, no
    ``framework_hints`` section, or the section is malformed.
    """
    if pkg_root is None:
        return {}
    manifest = _load_manifest(pkg_root)
    raw = manifest.get("framework_hints") or manifest.get("framework_hint_overrides")
    if not isinstance(raw, dict):
        return {}
    # Coerce all values to strings so downstream doesn't have to guess.
    return {str(k): ("" if v is None else str(v)) for k, v in raw.items()}
