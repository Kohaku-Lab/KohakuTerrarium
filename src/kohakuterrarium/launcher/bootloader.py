"""Prepare versioned launcher state and hand off to the active release.

The standard entry point executes the framework in a fresh process using the
active release's site-packages. Briefcase reuses :func:`prepare` but performs
an in-process handoff because its stub executable and isolated path file do
not support the standard ``PYTHONPATH`` execution model.
"""

import argparse
import os
import subprocess
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path

from kohakuterrarium.launcher import migration as _migration
from kohakuterrarium.launcher import settings as _settings
from kohakuterrarium.launcher.listing import list_version
from kohakuterrarium.launcher.log import get_logger
from kohakuterrarium.launcher.interpreter_mode import own_code
from kohakuterrarium.launcher.outside.trust import trust_as_the_system_does
from kohakuterrarium.launcher.package_install import PackageInstall, package_install
from kohakuterrarium.launcher.trouble.managed import repair_there, update_there
from kohakuterrarium.launcher.paths import (
    bundled_release_dir,
    package_deps_prefix,
    python_for,
    runtime_dir,
    scheme_site_dirs,
    settings_path,
    site_packages_dir,
    version_dir,
)
from kohakuterrarium.launcher.runtimes import make_current
from kohakuterrarium.launcher.splash.server import SplashServer
from kohakuterrarium.launcher.splash.window import run_with_splash
from kohakuterrarium.launcher.tree_ops import (
    TreeOpError,
    highest_runnable,
    read_active_pointer,
    read_manifest,
    runs_here,
)
from kohakuterrarium.launcher.trouble import words
from kohakuterrarium.launcher.trouble.kinds import said, trouble_of
from kohakuterrarium.launcher.trouble.tell import tell
from kohakuterrarium.launcher.update_runner import (
    ProgressCallback,
    UpdateResult,
    adopt_newer_bundle,
    first_install,
    maybe_update,
    package_release,
    reset as runner_reset,
    run_update,
)
from kohakuterrarium.launcher.terminal import (
    OLD_COMMAND_ENV,
    TerminalProgress,
    by_old_command,
    in_terminal,
)

_IS_WINDOWS = os.name == "nt"


@dataclass
class PrepareResult:
    """Describe whether setup finished or produced an active release.

    ``done`` directs the caller to exit with ``exit_code``. Otherwise,
    ``site_packages`` and the version paths identify the release to launch. ``error`` is
    the technical reason; ``said`` tells the person, in the language of the system.
    """

    exit_code: int = 0
    done: bool = False
    error: str | None = None
    said: str = ""
    version: str | None = None
    version_root: Path | None = None
    site_packages: Path | None = None


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="kt-launcher",
        description="KohakuTerrarium launcher — manages versioned releases.",
        add_help=False,  # Preserve --help for the framework after handoff.
    )
    parser.add_argument(
        "--reset-settings",
        action="store_true",
        help="Overwrite app-settings.json with defaults and exit.",
    )
    parser.add_argument(
        "--reset-runtime",
        action="store_true",
        help="Wipe runtime/versions/ and re-run first_install.",
    )
    parser.add_argument(
        "--no-exec",
        action="store_true",
        help="Resolve launcher state and exit (don't exec into the version tree).",
    )
    parser.add_argument(
        "--install",
        action="store_true",
        help="Install (or update to) the newest release from the feed with text "
        "progress, then exit (the one-line installers use this).",
    )
    parser.add_argument(
        "--bundled",
        action="store_true",
        help="With --install: the release in KT_BUNDLED_RELEASE_DIR instead, unless a "
        "newer one is there (the setup program for the terminal uses this).",
    )
    parser.add_argument(
        "--add-commands",
        action="store_true",
        help="With --install: also write the kt commands and put their folder on the "
        "PATH of the user, unless KT_NO_MODIFY_PATH is set.",
    )
    parser.add_argument(
        "--channel",
        choices=_settings.CHANNELS,
        default=None,
        help="With --install: the release channel to follow from now on; with beta "
        "the newest candidate now, and its release when that is out.",
    )
    parser.add_argument(
        "--feed-url",
        default=None,
        help="With --install: a custom feed (a folder or URL holding <channel>.json).",
    )
    parser.add_argument(
        "--splash-demo",
        action="store_true",
        help="Open the splash window with a scripted progress sequence.",
    )
    known, rest = parser.parse_known_args(argv)
    known.command = rest[0] if rest else ""
    return known


def prepare(
    argv: list[str] | None = None,
    *,
    progress: ProgressCallback | None = None,
) -> "PrepareResult":
    """Prepare the active release without executing it or changing import paths.

    Setup handles one-shot launcher modes, migration, first installation, and
    optional updates. The result either directs the caller to exit or provides
    the active release paths for a process or in-process handoff. First
    installation shows the splash window unless the caller supplies ``progress``
    and renders progress itself.
    """
    log = get_logger(starting=True)
    try:
        words_given = sys.argv[1:] if argv is None else list(argv)
        return _prepare(_parse_args(argv), words_given, progress, log)
    except OSError as e:
        log.error("launcher: could not prepare the runtime: %s", e)
        log.info("launcher: raised at", exc_info=True)
        return PrepareResult(exit_code=5, error=str(e), said=said(trouble_of(e)))


def _not_started(result: UpdateResult, *, exit_code: int = 5) -> PrepareResult:
    """Nothing to start, for the reason ``result`` gives."""
    return PrepareResult(
        exit_code=exit_code, error=result.error, said=said(result.trouble)
    )


def _is_about_the_install(argv: list[str]) -> bool:
    """Whether a command changes or ends this KT itself: an update that came before it
    would be what the command then goes back from, or removes."""
    match argv:
        case ["self-update" | "self-uninstall", *_] | ["serve", "stop", *_]:
            return True
    return False


def _prepare(
    args: argparse.Namespace,
    argv: list[str],
    progress: ProgressCallback | None,
    log,
) -> PrepareResult:
    runtime_dir().mkdir(parents=True, exist_ok=True)
    trust_as_the_system_does()

    if args.reset_settings:
        _settings.reset()
        log.info("launcher: reset settings (wrote defaults to %s)", settings_path())
        return PrepareResult(exit_code=0, done=True)

    if (package := package_install()) is not None and not args.splash_demo:
        return _prepare_package(package, args, progress, log)

    if args.reset_runtime:
        log.info("launcher: --reset-runtime running first_install fresh")
        if progress is None and in_terminal():
            progress = TerminalProgress()
        result = runner_reset(progress)
        if not result.ok:
            log.error("launcher: reset failed: %s", result.error)
            return replace(_not_started(result, exit_code=6), done=True)
        log.info("launcher: reset succeeded at version %s", result.version)
        _say_installed(result)
        return PrepareResult(exit_code=0, done=True)

    if args.splash_demo:
        return PrepareResult(exit_code=_run_splash_demo(log), done=True)

    # Legacy cleanup is idempotent and must precede settings-driven setup.
    if (wiped := _migration.wipe_legacy_venv()) is not None:
        log.info("launcher: removed the environment of an older KT at %s", wiped)

    cfg = _settings.load()

    if args.install:
        followed = cfg.channel
        try:
            return replace(_install(args, cfg, log), done=True)
        finally:
            if args.channel == "beta" and followed != "beta":
                _follow_releases()

    if progress is None and in_terminal():
        # started from a terminal wrapper: text lines instead of a splash window
        progress = TerminalProgress()

    if args.no_exec:
        ptr = read_active_pointer()
        log.info(
            "launcher: --no-exec — runtime_dir=%s active=%s bundled_release=%s "
            "feed.kind=%s channel=%s pinned=%s update_mode=%s",
            runtime_dir(),
            ptr.version if ptr else None,
            bundled_release_dir(),
            cfg.feed.kind,
            cfg.channel,
            cfg.pinned_version,
            cfg.update.mode,
        )
        return PrepareResult(exit_code=0, done=True)

    # What was installed here, the newest last.
    told: list[UpdateResult] = []
    pointer = read_active_pointer()
    if pointer is None:
        # First installation can block on extraction, download, and smoke
        # checks, so keep the shell visibly responsive with progress.
        log.info("launcher: no active pointer — first_install")
        if progress is not None:
            install_result = first_install(progress)
        else:
            install_result = run_with_splash(_first_install_with_progress)
        if not install_result.ok:
            log.error("launcher: first_install failed: %s", install_result.error)
            return _not_started(install_result)
        log.info("launcher: first_install succeeded at %s", install_result.version)
        pointer = read_active_pointer()
        if pointer is None:
            log.error("launcher: first_install reported ok but pointer absent")
            return _broken(7, "post-install pointer absent")
        told.append(install_result)
    else:
        adopted = adopt_newer_bundle(progress)
        if not adopted.ok:
            log.warning("launcher: bundled release not adopted (%s)", adopted.error)
        elif adopted.skipped_reason is None:
            log.info("launcher: adopted bundled release %s", adopted.version)
            told.append(adopted)
        pointer = read_active_pointer() or pointer
        if _is_about_the_install(argv):
            update_result = UpdateResult(ok=True, skipped_reason="not-now")
        elif isinstance(progress, TerminalProgress):
            update_result = maybe_update(TerminalProgress(unasked=True))
        else:
            update_result = maybe_update(progress)
        if not update_result.ok:
            log.info(
                "launcher: maybe_update reported failure (%s); "
                "starting the existing version anyway",
                update_result.error,
            )
        elif update_result.restart_required and update_result.version is not None:
            log.info(
                "launcher: maybe_update installed %s (auto mode)",
                update_result.version,
            )
            told.append(update_result)
            pointer = read_active_pointer()
            if pointer is None:
                log.error("launcher: post-update pointer absent")
                return _broken(7, "post-update pointer absent")

    version = pointer.version
    if not runs_here(version_dir(version)):
        # The desktop app and the terminal share the releases; one of them may have
        # moved to a newer Python already.
        found = highest_runnable()
        if found is not None:
            version = found.version
        else:
            result = run_update(progress)
            if not result.ok:
                log.error("launcher: no installed release runs: %s", result.error)
                return _not_started(result)
            version = result.version
            told.append(result)
        log.warning(
            "launcher: %s does not run here; running %s", pointer.version, version
        )
    if told and in_terminal():
        _say_installed(told[-1])
    target = version_dir(version)
    site = site_packages_dir(target)
    if not site.is_dir():
        log.error("launcher: site-packages missing at %s", site)
        return _broken(3, f"site-packages missing at {site}")

    return PrepareResult(
        exit_code=0,
        version_root=target,
        site_packages=site,
        version=version,
    )


def _broken(exit_code: int, error: str) -> PrepareResult:
    return PrepareResult(exit_code=exit_code, error=error, said=said(words.NO_RELEASE))


def _by(package: PackageInstall, update: bool) -> str:
    """How the package manager updates or else repairs ``package``."""
    command = package.update_command() if update else package.repair_command()
    if command and package.called:
        return words.say(words.ONLY_MANAGER, manager=package.called, command=command)
    there = update_there(package) if update else repair_there(package)
    return f"{there} {command}".rstrip()


def _prepare_package(
    package: PackageInstall,
    args: argparse.Namespace,
    progress: ProgressCallback | None,
    log,
) -> PrepareResult:
    """The release a system package brings: no feed, no active pointer, no update."""
    if args.install or (args.reset_runtime and package.in_place):
        return PrepareResult(exit_code=2, said=_by(package, args.install), done=True)
    if progress is None and in_terminal():
        progress = TerminalProgress()
    try:
        tree = package_release(package, progress, fresh=args.reset_runtime)
    except TreeOpError as e:
        log.error("launcher: the package's release is not usable: %s", e)
        return PrepareResult(
            exit_code=5, error=str(e), said=said(trouble_of(e), package)
        )
    version = str(read_manifest(tree).get("version") or tree.name)
    if args.reset_runtime:
        _say_installed(UpdateResult(ok=True, version=version))
    return PrepareResult(
        done=args.reset_runtime or args.no_exec,
        version_root=tree,
        site_packages=site_packages_dir(tree),
        version=version,
    )


def main(argv: list[str] | None = None) -> int:
    """Prepare the active release and replace the process with its CLI.

    One-shot modes return their exit code directly. Briefcase uses its separate
    in-process entry point instead of this execution path.
    """
    result = prepare(argv)
    if result.said:
        tell(result.said, result.error or "")
    if result.done or result.site_packages is None:
        return result.exit_code

    log = get_logger()
    forward = sys.argv[1:] if argv is None else list(argv)
    os.environ.update(_release_environment(result.version_root))
    if by_old_command():
        os.environ[OLD_COMMAND_ENV] = "1"
    # Only the command: what follows it may be a token or a key.
    log.info(
        "launcher: exec %s with kohakuterrarium.cli %s",
        python_for(result.version_root),
        *forward[:1] or [""],
    )
    return _hand_off(_release_command(result.version_root, forward))


def _release_environment(version_root: Path) -> dict[str, str]:
    """What a command of the release ``version_root`` finds around it."""
    env = {
        "PYTHONPATH": _build_pythonpath(version_root),
        "PYTHONNOUSERSITE": "1",
        "KT_LAUNCHER_EXEC": "1",
    }
    # what it starts runs on its own Python too, where the release has one
    if (python := python_for(version_root)).is_relative_to(version_root):
        env["KT_PYTHON"] = str(python)
    return env


def _release_command(version_root: Path, words_given: list[str]) -> list[str]:
    """``kt`` of the release ``version_root`` with ``words_given``."""
    # PYTHONPATH alone does not process the active release's .pth files.
    # An older release has no ``doors``.
    bootstrap = (
        "import importlib.util, runpy; "
        "from kohakuterrarium.launcher.interpreter_mode import activate_release; "
        "activate_release(sys.argv.pop(1)); "
        "doors = importlib.util.find_spec('kohakuterrarium.doors'); "
        "runpy.run_module('kohakuterrarium.doors' if doors else 'kohakuterrarium.cli', "
        "run_name='__main__', alter_sys=True)"
    )
    site = str(site_packages_dir(version_root))
    return [str(python_for(version_root)), *own_code(bootstrap, site, *words_given)]


def _install(args: argparse.Namespace, cfg, log) -> PrepareResult:
    """``--install``: the newest release of the (given) channel, installed and activated
    with progress on stderr; exit code 0 when it is in place, and the commands with
    ``--add-commands``."""
    if args.channel is not None or args.feed_url is not None:
        if args.channel is not None:
            cfg.channel = args.channel
        if args.feed_url is not None:
            cfg.feed.kind = "custom"
            cfg.feed.url = args.feed_url
        _settings.save(cfg)
        # a feed the settings refuse would quietly fall back to the default one
        if args.feed_url is not None and _settings.load().feed.url != args.feed_url:
            sentence = f"install failed: not a usable feed: {args.feed_url}"
            return PrepareResult(exit_code=2, said=sentence)
    progress = TerminalProgress()
    if read_active_pointer() is None:
        result = first_install(progress)
    elif args.bundled:
        result = adopt_newer_bundle(progress, asked=True)
    else:
        result = run_update(progress)
    pointer = read_active_pointer()
    if not result.ok or pointer is None:
        log.error("launcher: install failed: %s", result.error)
        return _not_started(result)
    make_current()
    if args.add_commands and (code := _add_commands(version_dir(pointer.version))):
        error = f"the kt commands were not created (code {code})"
        log.error("launcher: %s", error)
        return PrepareResult(exit_code=code, error=error, said=error)
    list_version(pointer.version)
    _say_installed(replace(result, version=result.version or pointer.version))
    return PrepareResult()


def _follow_releases() -> None:
    """Set the channel ``stable``, on which a candidate still finds the next ones."""
    cfg = _settings.load()
    cfg.channel = "stable"
    _settings.save(cfg)


def _add_commands(version_root: Path) -> int:
    """Have the release ``version_root`` write the ``kt`` commands; its exit code."""
    env = {**os.environ, **_release_environment(version_root)}
    path = [] if os.environ.get("KT_NO_MODIFY_PATH") else ["--add-to-path"]
    code = 0
    # a pinned release of KT 2 does not know the option
    for more in (path, []):
        command = _release_command(version_root, ["shims", "install", *more])
        code = subprocess.call(command, env=env, stdin=subprocess.DEVNULL)
        if code != 2:
            break
    return code


def _say_installed(result: UpdateResult) -> None:
    if sys.stderr is not None:
        print(words.say(words.INSTALLED, version=str(result.version)), file=sys.stderr)


def _hand_off(command: list[str]) -> int:
    """Replace this process with ``command``, or wait on it where exec cannot.

    Windows ``execv`` starts a new process and exits immediately, which returns the
    shell prompt before the command finishes.
    """
    if _IS_WINDOWS:
        started = subprocess.Popen(command)
        while True:
            try:
                return started.wait()
            except KeyboardInterrupt:
                continue  # Ctrl+C reaches the command too, which says how it ends
    os.execv(command[0], command)
    return 0  # Successful execv replaces the process before this return.


def _build_pythonpath(version_root) -> str:
    """Prepend the version's ``site-packages/`` and package deps dirs to PYTHONPATH."""
    site = str(site_packages_dir(version_root))
    deps = [str(d) for d in scheme_site_dirs(package_deps_prefix())]
    existing = os.environ.get("PYTHONPATH", "")
    if not existing:
        return os.pathsep.join([site, *deps])
    return os.pathsep.join([site, *deps, existing])


def _first_install_with_progress(srv: SplashServer) -> UpdateResult:
    """Run first_install behind the splash, mirroring progress into it."""
    srv.publish("Setting up", percent=5, message="")

    def _progress(phase: str, percent: float, msg: str) -> None:
        srv.publish(phase, percent=percent, message=msg)

    result = first_install(_progress)
    if result.ok:
        srv.publish("Ready", percent=100, message=str(result.version), status="ok")
        time.sleep(0.4)
    return result


def _run_splash_demo(log) -> int:
    """Run a scripted splash sequence and return a successful exit code."""
    log.info("launcher: --splash-demo running scripted sequence")
    run_with_splash(_splash_demo_sequence)
    return 0


def _splash_demo_sequence(srv: SplashServer) -> None:
    srv.publish("Starting…", percent=5, message="")
    time.sleep(0.8)
    srv.publish("Resolving feed", percent=20, message="stable.json")
    time.sleep(0.8)
    srv.publish(
        "Downloading",
        percent=55,
        message="kohakuterrarium-1.5.1-linux-x64-py3.13.tar.zst",
    )
    time.sleep(0.8)
    srv.publish("Smoke testing", percent=85, message="kt --version")
    time.sleep(0.4)
    srv.publish("Ready", percent=100, message="", status="ok")
    time.sleep(1.0)


__all__ = ["PrepareResult", "UpdateResult", "main", "prepare"]


if __name__ == "__main__":
    sys.exit(main())
