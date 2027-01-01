"""Expose ``kt`` and its companion commands on the terminal.

Two installation environments require different shim strategies:

- **Real-interpreter install** (``pip``/``pipx``/``uv``/dev): the console
  scripts already exist next to ``sys.executable``.  On POSIX we symlink
  them into ``~/.local/bin`` for users whose venv ``bin/`` isn't on PATH;
  on Windows we defer to ``pipx`` (its ``.exe`` launchers aren't freely
  relocatable).
- **Desktop bundle** (no external Python — the audience that needs this
  most): ``sys.executable`` *is* the Briefcase stub, which already routes
  ``<stub> cli …`` → ``__briefcase__`` → ``cli.main()``.  We write tiny
  *stub-forwarding* wrapper scripts (``exec "<stub>" cli "$@"``) into a
  user PATH dir.  This reuses the bundle's own ABI-matched runtime with no
  embedded-Python hunting.

The decision logic (:func:`build_plan`) is pure and fully injectable so it
unit-tests across (console|bundle)×(posix|windows) without touching the
filesystem; :func:`apply_plan` performs the writes.
"""

import os
import platform
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from kohakuterrarium.hosting.installs.words import say
from kohakuterrarium.launcher.terminal import TERMINAL_ENV
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.process.interpreter import (
    bundled_runtime,
    drop_verbatim_prefix,
    is_briefcase_runtime,
)

logger = get_logger(__name__)

# Bundle wrappers map standalone commands back to the corresponding ``kt`` mode.
SHIM_SUBCOMMANDS: dict[str, str | None] = {
    "kt": None,
    "kt-ui": "ui",
    "kt-cli": "cli",
    "kt-tui": "tui",
    "kt-link": "link",
}
KT_SHIM_MARKER = "kohakuterrarium-shim"
_SHIM_PYTHON = re.compile(r'KT_PYTHON="?([^"\n]+)"')

MODE_CONSOLE = "console-symlink"
MODE_BUNDLE = "bundle-wrapper"
MODE_RUNTIME = "bundled-python"
MODE_DEFER_PIPX = "defer-pipx"

_FROM_ENVIRONMENT = object()


@dataclass
class ShimItem:
    """Describe one planned shim filesystem action."""

    name: str
    action: str  # "symlink" | "wrapper" | "skip"
    dest: Path
    source: Path | None = None
    content: str | None = None
    missing: Path | None = None


@dataclass
class ShimPlan:
    """Describe a platform-specific shim installation plan."""

    mode: str
    target_dir: Path
    system: str = ""
    items: list[ShimItem] = field(default_factory=list)
    on_path: bool = False
    note: str = ""


def in_bundle() -> bool:
    """True when running inside the Briefcase desktop bundle."""
    return is_briefcase_runtime()


def _default_target_dir(system: str) -> Path:
    """Return the default user-level shim directory for a platform."""
    if system == "Windows":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home())
        return Path(base) / "KohakuTerrarium" / "bin"
    return Path.home() / ".local" / "bin"


def _path_contains(target_dir: Path, path_env: str) -> bool:
    """Return whether PATH contains the target directory."""
    try:
        target = target_dir.resolve()
    except OSError:
        target = target_dir
    for entry in path_env.split(os.pathsep):
        if not entry:
            continue
        try:
            if Path(entry).resolve() == target:
                return True
        except OSError:
            continue
    return False


def _wrapper_content(system: str, executable: str, subcmd: str | None) -> str:
    """Build a platform wrapper that forwards to the bundled executable."""
    sub = f" {subcmd}" if subcmd else ""
    if system == "Windows":
        return f'@echo off\nrem {KT_SHIM_MARKER}\n"{executable}"{sub} %*\n'
    return f'#!/bin/sh\n# {KT_SHIM_MARKER}\nexec "{executable}"{sub} "$@"\n'


def _runtime_wrapper_content(
    system: str, runtime: tuple[str, str], subcmd: str | None
) -> str:
    """Build a wrapper that runs the launcher on the shipped interpreter."""
    python, bootstrap = runtime
    sub = f" {subcmd}" if subcmd else ""
    if system == "Windows":
        python, bootstrap = drop_verbatim_prefix(python), drop_verbatim_prefix(
            bootstrap
        )
        return (
            f"@echo off\nrem {KT_SHIM_MARKER}\nsetlocal\n"
            f'set "PYTHONPATH={bootstrap}"\nset "PYTHONNOUSERSITE=1"\n'
            f'set "KT_PYTHON={python}"\nset "KT_BOOTSTRAP_DIR={bootstrap}"\n'
            f'set "{TERMINAL_ENV}=1"\n'
            # on one line: cmd reads on in this file, which may be another one by then
            f'"{python}" -P -m kohakuterrarium.launcher{sub} %* '
            "& call exit /b %%ERRORLEVEL%%\n"
        )
    # the runtime is named again so `kt shims` / `kt self-update` from here know it
    return (
        f"#!/bin/sh\n# {KT_SHIM_MARKER}\n"
        f'PYTHONPATH="{bootstrap}" PYTHONNOUSERSITE=1 '
        f'KT_PYTHON="{python}" KT_BOOTSTRAP_DIR="{bootstrap}" {TERMINAL_ENV}=1 '
        f'exec "{python}" -P -m kohakuterrarium.launcher{sub} "$@"\n'
    )


def _dest_for(target_dir: Path, name: str, system: str) -> Path:
    """Return the platform-specific destination for a shim name."""
    return target_dir / (f"{name}.cmd" if system == "Windows" else name)


def build_plan(
    *,
    system: str | None = None,
    bundle: bool | None = None,
    scripts_dir: Path | None = None,
    target_dir: Path | None = None,
    executable: str | None = None,
    path_env: str | None = None,
    runtime: tuple[str, str] | None | object = _FROM_ENVIRONMENT,
) -> ShimPlan:
    """Decide what shims to create. Pure: no filesystem writes.

    All inputs are injectable so the matrix (console|bundle|runtime)×
    (posix|windows) is unit-testable.  ``scripts_dir`` existence is *probed*
    (read-only) only to mark missing console scripts as skipped.
    """
    system = system or platform.system()
    runtime = bundled_runtime() if runtime is _FROM_ENVIRONMENT else runtime
    executable = executable or sys.executable
    bundle = in_bundle() if bundle is None else bundle
    # The interpreter of a virtual environment links to one that has no scripts.
    scripts_dir = scripts_dir or Path(os.path.abspath(executable)).parent
    target_dir = target_dir or _default_target_dir(system)
    path_env = os.environ.get("PATH", "") if path_env is None else path_env

    on_path = _path_contains(target_dir, path_env)

    if runtime:
        items = [
            ShimItem(
                name=name,
                action="wrapper",
                dest=_dest_for(target_dir, name, system),
                content=_runtime_wrapper_content(system, runtime, sub),
            )
            for name, sub in SHIM_SUBCOMMANDS.items()
        ]
        note = say(
            "The commands start KT with its own Python (desktop app or terminal "
            "install)."
        )
        return ShimPlan(MODE_RUNTIME, target_dir, system, items, on_path, note)

    if bundle:
        items = [
            ShimItem(
                name=name,
                action="wrapper",
                dest=_dest_for(target_dir, name, system),
                content=_wrapper_content(system, executable, sub),
            )
            for name, sub in SHIM_SUBCOMMANDS.items()
        ]
        note = say("The commands lead to the desktop app.")
        return ShimPlan(MODE_BUNDLE, target_dir, system, items, on_path, note)

    if system == "Windows":
        return ShimPlan(
            MODE_DEFER_PIPX,
            target_dir,
            system,
            [],
            on_path,
            say(
                "On Windows, install for the terminal with: {command}",
                command="pipx install kohakuterrarium",
            ),
        )

    items = []
    for name in SHIM_SUBCOMMANDS:
        source = scripts_dir / name
        if source.exists():
            items.append(
                ShimItem(
                    name=name,
                    action="symlink",
                    dest=_dest_for(target_dir, name, system),
                    source=source,
                )
            )
        else:
            items.append(
                ShimItem(
                    name=name,
                    action="skip",
                    dest=_dest_for(target_dir, name, system),
                    missing=source,
                )
            )
    return ShimPlan(MODE_CONSOLE, target_dir, system, items, on_path, "")


def apply_plan(plan: ShimPlan) -> list[str]:
    """Create the planned symlinks / wrappers. Returns human-readable lines."""
    messages: list[str] = []
    if plan.mode == MODE_DEFER_PIPX:
        return [plan.note]

    plan.target_dir.mkdir(parents=True, exist_ok=True)
    for item in plan.items:
        if item.action == "skip":
            left_out = "{name} is left out: {path} is not there"
            messages.append(say(left_out, name=item.name, path=item.missing))
            continue
        # Replacement is intentional only for shims we own, so reinstalling
        # repairs stale targets without deleting an unrelated user command.
        if item.dest.is_symlink() or item.dest.exists():
            if not is_ours(item.dest):
                messages.append(
                    say("{path} stays: it is not a command of KT", path=item.dest)
                )
                continue
            if item.content is not None and _reads(item.dest, item.content):
                messages.append(say("{path} is written", path=item.dest))
                continue
        try:
            messages.append(_make(item))
        except OSError as exc:
            failed = "{path} could not be replaced: {reason}"
            messages.append(say(failed, path=item.dest, reason=exc))
    return messages


def _make(item: ShimItem) -> str:
    """Put one shim in the place of whatever is there, in one step."""
    fresh = item.dest.with_name(f"{item.dest.name}.new")
    fresh.unlink(missing_ok=True)
    if item.content is not None:
        fresh.write_text(item.content, encoding="utf-8")
        os.chmod(fresh, 0o755)
        said = say("{path} is written", path=item.dest)
    else:
        os.symlink(item.source, fresh)
        said = say("{path} leads to {target}", path=item.dest, target=item.source)
    os.replace(fresh, item.dest)
    return said


def _reads(dest: Path, content: str) -> bool:
    """Whether the wrapper ``dest`` already has this ``content``."""
    try:
        return not dest.is_symlink() and dest.read_text(encoding="utf-8") == content
    except OSError:
        return False


def shim_path(plan: ShimPlan, name: str) -> Path:
    """Where ``plan`` puts the shim called ``name``."""
    return _dest_for(plan.target_dir, name, plan.system)


def is_ours(dest: Path) -> bool:
    """True if ``dest`` is a shim we created (symlink to a kt script, or a
    wrapper carrying our marker)."""
    if dest.is_symlink():
        try:
            target = os.readlink(dest)
        except OSError:
            return False
        return Path(target).name in SHIM_SUBCOMMANDS
    if dest.is_file():
        try:
            return KT_SHIM_MARKER in dest.read_text(encoding="utf-8")
        except OSError:
            return False
    return False


def _runs_another_install(current: str, ours: str) -> bool:
    """Whether the wrapper text ``current`` runs an interpreter that is there and not
    the one of ``ours``."""
    theirs, mine = (_SHIM_PYTHON.search(text) for text in (current, ours))
    if theirs is None or (mine is not None and theirs[1] == mine[1]):
        return False
    return Path(theirs[1]).exists()


def refresh_installed_shims() -> list[str]:
    """Rewrite installed wrapper shims whose contents differ from what this install
    would write, so a reinstall or a move does not leave them pointing at nothing.

    Only shims we own are touched, none are created, and those of another install
    that is still there stay as they are.
    """
    plan = build_plan()
    if plan.mode == MODE_DEFER_PIPX:
        return []
    stale = []
    for item in plan.items:
        if item.action != "wrapper" or item.content is None:
            continue
        if not (item.dest.is_file() and is_ours(item.dest)):
            continue
        try:
            current = item.dest.read_text(encoding="utf-8")
        except OSError:
            continue
        if current != item.content and not _runs_another_install(current, item.content):
            stale.append(item)
    if not stale:
        return []
    plan.items = stale
    return apply_plan(plan)
