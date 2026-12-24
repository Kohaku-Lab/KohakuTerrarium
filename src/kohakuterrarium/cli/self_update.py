"""``kt self-update`` — CLI parity for the launcher's update flow.

The launcher is the only component that updates a managed install. This
verb is a thin client over :mod:`launcher.update_runner`:

- **Launcher install** (active pointer + interpreter under
  ``runtime/versions/``) → call :func:`launcher.update_runner.run_update`
  with optional one-shot overrides (`--channel`, `--feed-url`, `--pin`).
- **System package** (apt, dnf, brew, winget) → name the command of that package
  manager; the files are left alone.
- **Anything else** (dev install via ``pip install -e .``, lab worker
  node, pipx) → refuse with a one-line explanation.
  No more "fall back to pip" — the framework process running outside
  the launcher is by definition not something we manage.
"""

import argparse
import importlib.metadata
import shutil
import sys
from pathlib import Path

from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.cli.install.told import several_lines, update_lines
from kohakuterrarium.launcher import settings as _launcher_settings
from kohakuterrarium.launcher.feeds import (
    FeedError,
    resolve_feed,
)
from kohakuterrarium.launcher.migration import is_launcher_install
from kohakuterrarium.launcher.package_install import PackageInstall, package_install
from kohakuterrarium.launcher.paths import site_packages_dir, terminal_dir, version_dir
from kohakuterrarium.launcher.tree_ops import read_active_pointer
from kohakuterrarium.launcher.update_runner import (
    probe_only,
    rollback,
    run_update,
)
from kohakuterrarium.utils.container import in_container


def _print(line: str) -> None:
    """Write and flush one status line."""
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def _current_version() -> str | None:
    """Return the installed distribution version when available."""
    try:
        return importlib.metadata.version("kohakuterrarium")
    except importlib.metadata.PackageNotFoundError:
        return None


def _apply_overrides(args: argparse.Namespace) -> None:
    """Apply ``--channel``, ``--feed-url``, ``--pin`` overrides to settings.

    Persisted so the next launcher launch inherits the new choice —
    matches the GUI's behaviour where the dropdown is sticky.
    """
    cfg = _launcher_settings.load()
    touched = False
    if args.channel is not None:
        cfg.channel = args.channel
        touched = True
    if args.feed_url is not None:
        cfg.feed.kind = "custom"
        cfg.feed.url = args.feed_url
        touched = True
    if args.pin is not None:
        cfg.pinned_version = args.pin or None
        touched = True
    if touched:
        _launcher_settings.save(cfg)


def _tell_other_ways(version: str) -> int:
    """Say how an install that is not the launcher's is updated."""
    own = (
        "KT {version} was not installed by its own installer, so it does not "
        "update itself."
    )
    if in_container():
        _print(
            say(
                "KT runs in a container here. To update it, get the new image and make "
                "the container again with the same volume, which holds the data."
            )
        )
        return 2
    _print(say(own, version=version))
    _print(say("Update it the way you installed it:"))
    _print("  pip install -U kohakuterrarium")
    _print("  pipx upgrade kohakuterrarium")
    _print(f"  git pull  ({say('in your checkout')})")
    return 2


def _check(current: str) -> int:
    """Print the newest version; 0 when it is newer, 1 when it runs already, 2 unknown."""
    result = probe_only()
    if not result.ok:
        _print(f"kt self-update: probe failed — {reason(result.error)}")
        return 2
    _print(f"kt self-update: current={current}; latest={result.version}")
    return 0 if result.skipped_reason != "up-to-date" else 1


def _tell_package(package: PackageInstall, current: str) -> int:
    """Say what is newest and which command of the package manager installs it."""
    _check(current)
    for line in (*update_lines(package), *several_lines()):
        _print(line)
    return 2


def self_update_cli(args: argparse.Namespace) -> int:
    """Run update, probe, dry-run, or rollback for a launcher install."""
    cur = _current_version() or "unknown"
    package = package_install()

    if package is None and not is_launcher_install():
        return _tell_other_ways(cur)
    if args.check_only and package is not None:
        return _check(cur)
    if package is not None:
        return _tell_package(package, cur)

    _apply_overrides(args)

    if args.check_only:
        return _check(cur)

    if args.rollback:
        result = rollback()
        if not result.ok:
            _print(f"kt self-update: rollback failed — {result.error}")
            return 1
        _print(
            f"kt self-update: pointer reverted to {result.version}; restart to use it"
        )
        return 0

    if args.dry_run:
        cfg = _launcher_settings.load()
        try:
            target = resolve_feed(cfg, force_refresh=True)
        except FeedError as e:
            _print(f"kt self-update: dry-run resolution failed — {reason(e)}")
            return 2
        ptr = read_active_pointer()
        active = ptr.version if ptr else "<none>"
        _print(
            f"kt self-update: --dry-run; would install {target.version} "
            f"(active={active}, feed={cfg.feed.kind}, channel={cfg.channel})"
        )
        return 0

    result = run_update(ahead=True)
    if not result.ok:
        _print(f"kt self-update: failed — {reason(result.error)}")
        return 1
    if result.skipped_reason == "up-to-date":
        _print(f"kt self-update: already on {result.version}; no change")
        _tell_of_others()
        return 0
    refreshed = refresh_terminal_launcher()
    if refreshed:
        _print(f"kt self-update: launcher refreshed in {refreshed}")
    _print(f"kt self-update: updated to {result.version}; restart the app to use it")
    _tell_of_others()
    return 0


def _tell_of_others() -> None:
    for line in several_lines():
        _print(line)


def refresh_terminal_launcher() -> Path | None:
    """The terminal install's launcher copy brought up to the new active release (the
    desktop app's own copy is updated with the app); its directory, or None."""
    bootstrap = terminal_dir() / "bootstrap"
    ptr = read_active_pointer()
    if ptr is None or not (bootstrap / "kohakuterrarium" / "launcher").is_dir():
        return None
    source = (
        site_packages_dir(version_dir(ptr.version)) / "kohakuterrarium" / "launcher"
    )
    if not source.is_dir():
        return None
    target = bootstrap / "kohakuterrarium" / "launcher"
    staged = target.with_name("launcher.new")
    old = target.with_name("launcher.old")
    try:
        shutil.rmtree(staged, ignore_errors=True)
        shutil.copytree(
            source, staged, ignore=shutil.ignore_patterns("__pycache__", "android.py")
        )
        shutil.rmtree(old, ignore_errors=True)
        target.rename(old)
        try:
            staged.rename(target)
        except OSError:
            old.rename(target)  # the previous launcher stays in place
            raise
    except OSError as exc:
        shutil.rmtree(staged, ignore_errors=True)
        _print(
            f"kt self-update: the launcher copy was not refreshed ({exc}); it still works"
        )
        return None
    shutil.rmtree(old, ignore_errors=True)
    return bootstrap


__all__ = ["self_update_cli"]
