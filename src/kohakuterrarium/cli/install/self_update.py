"""``kt self-update`` — CLI parity for the launcher's update flow.

The launcher is the only component that updates a managed install. This
verb is a thin client over :mod:`launcher.update_runner`:

- **Launcher install** (active pointer + interpreter under
  ``runtime/versions/``) → call :func:`launcher.update_runner.run_update`
  with optional one-shot overrides (`--channel`, `--feed-url`, `--pin`).
- **System package** (apt, dnf, brew, any other) → name the package manager and
  its command, where KT knows it; the files are left alone.
- **Anything else** (dev install via ``pip install -e .``, lab worker
  node, pipx) → refuse with a one-line explanation.
  No more "fall back to pip" — the framework process running outside
  the launcher is by definition not something we manage.
"""

import argparse
import importlib.metadata
import shutil
import sqlite3
import sys
from pathlib import Path

from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.cli.install.told import several_lines, update_lines
from kohakuterrarium.launcher import settings as _launcher_settings
from kohakuterrarium.launcher.feeds import (
    FeedError,
    followed,
    resolve_feed,
)
from kohakuterrarium.launcher.migration import is_launcher_install
from kohakuterrarium.launcher.package_install import PackageInstall, package_install
from kohakuterrarium.launcher.paths import site_packages_dir, version_dir
from kohakuterrarium.launcher.runtimes import BOOTSTRAP, current_runtime
from kohakuterrarium.launcher.terminal import TerminalProgress
from kohakuterrarium.launcher.tree_ops import (
    knows_limited_accounts,
    read_active_pointer,
    session_format,
)
from kohakuterrarium.launcher.trouble import kinds as trouble
from kohakuterrarium.launcher.trouble.managed import update_there
from kohakuterrarium.launcher.update_runner import (
    UpdateResult,
    probe_only,
    rollback,
    run_update,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.container import in_container

fit_bundled_to = deferred("kohakuterrarium.packages.bundled:fit_bundled_to")
load_auth_config = deferred("kohakuterrarium.api.auth.config:load_auth_config")
limited_accounts = deferred(
    "kohakuterrarium.api.auth.accounts.first_admin:limited_accounts"
)

logger = get_logger(__name__)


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


def _check(current: str, command: str = "kt self-update") -> int:
    """Print the newest version and the ``command`` that installs it, when there is one to
    name; 0 when it is newer, 1 when it runs already, 2 unknown."""
    result = probe_only()
    if not result.ok:
        _tell_failed("KT could not ask for the newest version: {reason}", result)
        return 2
    if result.skipped_reason == "up-to-date":
        _print(say("{version} is the newest version.", version=result.version))
        return 1
    newer = (
        "There is a newer version: {version}. This one is {current}. To update: "
        "{command}"
    )
    if not command:
        newer = "There is a newer version: {version}. This one is {current}."
    values = {"version": result.version, "current": current}
    _print(say(newer, command=command, **values))
    return 0


def _tell_failed(sentence: str, result: UpdateResult) -> None:
    """Say what did not work and why: what a person can do, then the cause itself."""
    if result.trouble in (trouble.words.NO_RELEASE, ""):
        _print(say(sentence, reason=reason(result.error)))
        return
    _print(say(sentence, reason=trouble.said(result.trouble)))
    _print(say("Reason: {reason}", reason=result.error))


def _tell_package(package: PackageInstall, current: str) -> int:
    """Say what is newest and which command of the package manager installs it."""
    _check(current, "")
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
        if package.update_command():
            return _check(cur)
        found = _check(cur, "")
        if found == 0:
            _print(update_there(package))
        return found
    if package is not None:
        return _tell_package(package, cur)

    _apply_overrides(args)

    if args.check_only:
        return _check(cur)

    if args.rollback:
        left = read_active_pointer()
        result = rollback()
        if not result.ok:
            _tell_failed(
                "The older version could not be brought back: {reason}", result
            )
            return 1
        fit_bundled_to(result.version)
        back = "KT is back at {version} from its next start on."
        _print(say(back, version=result.version))
        if left and session_format(result.version) < session_format(left.version):
            older = (
                "{version} opens your conversations as it left them. What was said and "
                "done since is there again once you return to {current}."
            )
            _print(say(older, version=result.version, current=left.version))
        _tell_unlimited(result.version)
        return 0

    if args.dry_run:
        cfg = _launcher_settings.load()
        try:
            target = resolve_feed(cfg, force_refresh=True)
        except FeedError as e:
            unknown = "KT could not ask for the newest version: {reason}"
            _print(say(unknown, reason=reason(e)))
            return 2
        ptr = read_active_pointer()
        active = ptr.version if ptr else say("none")
        would = (
            "Would install {version}. Now: {current}, from {feed}, channel {channel}. "
            "Nothing was changed."
        )
        values = {"feed": cfg.feed.kind, "channel": followed(cfg).channel}
        _print(say(would, version=target.version, current=active, **values))
        return 0

    result = run_update(progress=TerminalProgress(), ahead=True)
    if not result.ok:
        _tell_failed("The update did not work: {reason}", result)
        return 1
    if result.skipped_reason == "up-to-date":
        _print(say("{version} is the newest version.", version=result.version))
        _tell_of_others()
        return 0
    refresh_terminal_launcher()
    fit_bundled_to(result.version)
    updated = "KT is updated to {version}. Start it again to use it."
    _print(say(updated, version=result.version))
    _tell_of_others()
    return 0


def _tell_unlimited(version: str) -> None:
    """Say which accounts ``version`` would not keep to their folders."""
    if knows_limited_accounts(version):
        return
    try:
        count = limited_accounts(load_auth_config())
    except (OSError, sqlite3.Error) as exc:
        logger.warning("cannot read the accounts", error=str(exc))
        return
    one = (
        "{version} does not know limits to folders: 1 account could then use all "
        "folders and run commands."
    )
    many = (
        "{version} does not know limits to folders: {count} accounts could then use "
        "all folders and run commands."
    )
    if count:
        _print(say(one if count == 1 else many, version=version, count=count))


def _tell_of_others() -> None:
    for line in several_lines():
        _print(line)


def refresh_terminal_launcher() -> Path | None:
    """The terminal install's launcher copy brought up to the new active release (the
    desktop app's own copy is updated with the app); its directory, or None."""
    runtime, ptr = current_runtime(), read_active_pointer()
    if runtime is None or ptr is None:
        return None
    bootstrap = runtime / BOOTSTRAP
    if not (bootstrap / "kohakuterrarium" / "launcher").is_dir():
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
        left = (
            "The program that starts KT was not renewed ({reason}). The one that is "
            "there still works."
        )
        _print(say(left, reason=exc))
        return None
    shutil.rmtree(old, ignore_errors=True)
    return bootstrap


__all__ = ["self_update_cli"]
