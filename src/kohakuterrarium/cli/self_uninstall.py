"""``kt self-uninstall`` — remove what the one-line installer put on this machine.

Removes the ``kt`` wrappers (``kt shims``), their folder's entry on the user's PATH (on
Windows in the registry, elsewhere in the shell's start file), and the launcher runtime
(``~/.kohakuterrarium/runtime``: the terminal install's interpreter and launcher, and the
release trees). Config, sessions and packages stay unless ``--purge`` removes the whole
``~/.kohakuterrarium``. A desktop app, if any, reinstalls its bundled release on its next start.

A KT that a package manager installed keeps its files: this ends its server and what it
starts at login, removes its wrappers, and names the command that removes the package.

A background KT server running from the runtime is stopped first. The running interpreter is
part of what goes: on Windows, where a running program (and the ``.cmd`` wrapper cmd.exe is
still reading) cannot be deleted, the removal finishes in a detached PowerShell once this
command and the launcher that started it have exited.
"""

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path

from kohakuterrarium.cli.serve import serve_stop_cli, state_path
from kohakuterrarium.cli.shell_path import remove_from_path
from kohakuterrarium.cli.shims import SHIM_SUBCOMMANDS, _dest_for, build_plan, is_ours
from kohakuterrarium.cli.install.shims import shims_uninstall
from kohakuterrarium.launcher.migration import is_launcher_install
from kohakuterrarium.launcher.package_install import PackageInstall, package_install
from kohakuterrarium.launcher.paths import (
    config_home,
    package_releases_dir,
    runtime_dir,
    terminal_dir,
)
from kohakuterrarium.serving.at_login.server import ServerStart
from kohakuterrarium.serving.at_login.worker import LoginStart, installed_from
from kohakuterrarium.utils.user_path import is_on_user_path, remove_from_user_path


def _targets(purge: bool) -> list[Path]:
    """What goes: everything, or the runtime where an installer put one in place."""
    if purge:
        return [config_home()]
    here = is_launcher_install() or terminal_dir().exists()
    return [runtime_dir()] if here else []


def _server_from(targets: list[Path]) -> bool:
    """Whether the background server runs from, or works in, one of ``targets``."""
    if any(t.resolve() in state_path().resolve().parents for t in targets):
        return state_path().exists()
    try:
        state = json.loads(state_path().read_text(encoding="utf-8"))
        python = Path(str(state.get("python", ""))).resolve()
    except (OSError, ValueError):
        return False
    return any(t.resolve() in python.parents for t in targets)


def _our_shims() -> list[Path]:
    plan = build_plan()
    found = []
    for name in SHIM_SUBCOMMANDS:
        dest = _dest_for(plan.target_dir, name, plan.system)
        if dest.exists() and is_ours(dest):
            found.append(dest)
    return found


def _leave_user_path() -> None:
    """Take the folder of the wrappers off the PATH new terminals get."""
    folder = build_plan().target_dir
    try:
        if is_on_user_path(folder):
            remove_from_user_path(folder)
            print(f"removed {folder} from your PATH")
    except OSError as exc:
        print(f"{folder} is still on your PATH: {exc}")


def _at_login(targets: list[Path]) -> list[LoginStart]:
    """What this install starts at login: workers and the server."""
    return [*installed_from(targets), *installed_from(targets, ServerStart)]


def _leave_login(targets: list[Path]) -> None:
    """Stop what this install starts at login, and take the starts away."""
    try:
        for start in _at_login(targets):
            start.off()
            stopped = "stopped it, and " if start.stop() else ""
            print(f"{start.title} ({start.home}): {stopped}removed its start")
    except OSError as exc:
        print(f"KT may still be started at login: {exc}")


def _ps_quote(path: Path) -> str:
    return "'" + str(path).replace("'", "''") + "'"


def _remove_later(paths: list[Path]) -> None:
    """Windows: delete ``paths`` once this process and its parent (the launcher) are gone.

    The folder of the commands goes too when nothing is left in it.
    """
    pids = ",".join(str(p) for p in {os.getpid(), os.getppid()})
    items = ",".join(_ps_quote(p) for p in paths)
    commands = build_plan().target_dir
    script = (
        f"Wait-Process -Id {pids} -ErrorAction SilentlyContinue; Start-Sleep -Seconds 2; "
        f"foreach ($p in @({items})) "
        "{ Remove-Item -LiteralPath $p -Recurse -Force -ErrorAction SilentlyContinue }; "
        f"foreach ($p in @({_ps_quote(commands)},{_ps_quote(commands.parent)})) "
        "{ if ((Test-Path -LiteralPath $p) -and -not (Get-ChildItem -LiteralPath $p -Force)) "
        "{ Remove-Item -LiteralPath $p -Force -ErrorAction SilentlyContinue } }"
    )
    # no window (a DETACHED_PROCESS PowerShell never starts); out of the terminal's job when
    # allowed, so closing the terminal does not end it
    base = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
        subprocess, "CREATE_NEW_PROCESS_GROUP", 0
    )
    breakaway = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)
    for flags in (base | breakaway, base):
        try:
            subprocess.Popen(  # noqa: S603 - a fixed script over our own paths
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                creationflags=flags,
                close_fds=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return
        except OSError:
            continue


def _stop_server(targets: list[Path]) -> bool:
    """End the background server that runs from ``targets``; False when it stays."""
    if not _server_from(targets):
        return True
    print("Stopping the background KT server running from this install...")
    if serve_stop_cli(argparse.Namespace(timeout=30)) == 0:
        return True
    print("Nothing was removed. Run this command again once the server is gone.")
    return False


def _leave_package(package: PackageInstall, args: argparse.Namespace) -> int:
    """All but the package itself, which only its manager may remove."""
    owned = [package.root, package_releases_dir()]
    data = [config_home()] if args.purge else [package_releases_dir()]
    data = [path for path in data if path.exists()]
    if not args.yes:
        starts = [f"the start at login of {s.title}" for s in _at_login(owned)]
        what = ", ".join([*map(str, data), *starts]) or "nothing else"
        if not _confirm(f"This removes its kt commands and {what}. Continue? [y/N] "):
            print("Cancelled (pass -y to skip the question).")
            return 1
    if not _stop_server([*owned, *data]):
        return 1
    _leave_login(owned)
    plan = build_plan()
    for item in plan.items:
        if item.content and is_ours(item.dest):
            if item.dest.read_text(encoding="utf-8") == item.content:
                item.dest.unlink()
                print(f"removed {item.dest}")
    for path in data:
        shutil.rmtree(path, ignore_errors=True)
        print(f"removed {path}")
    if not args.purge:
        print(f"Your config and sessions are kept in {config_home()}.")
    print(f"Now remove the package:  {package.remove_command()}")
    return 0


def _confirm(question: str) -> bool:
    try:
        return input(question).strip().lower() in ("y", "yes")
    except EOFError:  # no terminal to answer from
        return False


def self_uninstall_cli(args: argparse.Namespace) -> int:
    """Remove the wrappers and the runtime (``--purge``: all KohakuTerrarium data)."""
    if package := package_install():
        return _leave_package(package, args)
    targets = [p for p in _targets(args.purge) if p.exists()]
    whole = is_launcher_install()
    if not args.yes:
        workers = [f"the start at login of {s.title}" for s in _at_login(targets)]
        what = ", ".join([*map(str, targets), *workers]) or "nothing else"
        if not _confirm(f"This removes the kt commands and {what}. Continue? [y/N] "):
            print("Cancelled (pass -y to skip the question).")
            return 1
    if not _stop_server(targets):
        return 1
    _leave_user_path()
    _leave_login(targets)
    if os.name == "nt":
        shims = _our_shims()
        _remove_later([*shims, *targets])
        for path in [*shims, *targets]:
            print(f"removing {path} (finishes once this command has exited)")
    else:
        shims_uninstall()
        for path in remove_from_path(Path.home()):
            print(f"removed the PATH line from {path}")
        for path in targets:
            shutil.rmtree(path, ignore_errors=True)
            print(f"removed {path}")
    if whole:
        print("KohakuTerrarium is uninstalled.")
    else:
        print(
            "KohakuTerrarium itself stays: this one was not put here by its installer."
        )
        print("Remove it the way you installed it:")
        print("  pip uninstall kohakuterrarium")
        print("  pipx uninstall kohakuterrarium")
    if not args.purge:
        print(f"Your config and sessions are kept in {config_home()}.")
    return 0


__all__ = ["self_uninstall_cli"]
