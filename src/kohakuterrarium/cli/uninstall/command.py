"""``kt self-uninstall``: remove what KT put on this computer, and say how to remove KT.

It lists everything first: the server and what starts at login, the commands and their
place on PATH, the runtime of the launcher, and what KT downloaded. Sessions, settings,
keys, packages and the desktops of creatures stay unless ``--purge`` removes them too.
Files of pip, uv, pipx, a package manager or the desktop app are left to those: the last
line names the command. What another KT on this computer uses stays with that one.
"""

import argparse
import asyncio
import json
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from kohakuterrarium.cli.install.told import described
from kohakuterrarium.cli.serve.serve import serve_stop_cli, state_path
from kohakuterrarium.cli.uninstall.commands import leave_path, own_commands
from kohakuterrarium.cli.uninstall.desktop import (
    window_cache,
    window_files,
    window_remembers,
)
from kohakuterrarium.cli.uninstall.fetched import Fetched, fetched, size_of
from kohakuterrarium.cli.uninstall.later import remove_later
from kohakuterrarium.cli.uninstall.open import still_open
from kohakuterrarium.cli.uninstall.own import (
    is_desktop_app,
    is_inside,
    is_shared,
    other_commands,
    own_folders,
    runtime_parts,
)
from kohakuterrarium.cli.uninstall.services import service_commands
from kohakuterrarium.cli.words import say
from kohakuterrarium.hosting.at_login.server import ServerStart
from kohakuterrarium.hosting.at_login.worker import (
    LoginStart,
    installed_from,
    started_from,
)
from kohakuterrarium.hosting.installs.shims import build_plan
from kohakuterrarium.launcher.listing import unlist
from kohakuterrarium.launcher.migration import is_launcher_install
from kohakuterrarium.launcher.package_install import package_install
from kohakuterrarium.launcher.paths import config_home, runtime_dir, terminal_dir
from kohakuterrarium.launcher.trouble.managed import remove_there
from kohakuterrarium.link.client.files import home as link_home
from kohakuterrarium.machines.joined.places import places
from kohakuterrarium.utils.install.kind import python_install
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.path import real_path
from kohakuterrarium.utils.moved import here

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.budding.copies import Copy

# With the client of MCP servers or the engine, and only for ``--purge``.
forget_logins = deferred("kohakuterrarium.cli.uninstall.logins:forget_logins")
copies_with_work = deferred("kohakuterrarium.cli.uninstall.buds:copies_with_work")
take_back = deferred("kohakuterrarium.cli.uninstall.buds:take_back")

_MB = 1_000_000
# The package of the app and the folder it lies in, whatever a packager calls the package.
_DESKTOP_PACKAGE = "kohakuterrarium"


@dataclass
class Plan:
    """What goes; all of it is on this computer."""

    server: bool
    starts: list[LoginStart]
    commands: list[Path]
    runtime: list[Path]
    window: list[Path]
    cache: list[Path]
    remembers: bool
    downloads: list[Fetched]
    # the config folder with everything in it, but for the copies of projects that hold work
    data: Path | None
    copies: list["Copy"]

    @property
    def files(self) -> list[Path]:
        """All that is deleted beside the commands and the downloads."""
        if self.data is None:
            return [*self.runtime, *self.window, *self.cache]
        apart = [one for one in self.runtime if not is_inside(one, [self.data])]
        kept = [one.root for one in self.copies]
        data = _all_but(kept, real_path(self.data)) if kept else [self.data]
        return [*data, *apart, *self.window]


def _all_but(kept: list[Path], folder: Path) -> list[Path]:
    """What to delete of ``folder`` so that all of it goes but the folders ``kept``."""
    if folder in kept:
        return []
    if not any(one.is_relative_to(folder) for one in kept):
        return [folder]
    return [path for one in folder.iterdir() for path in _all_but(kept, one)]


def _runs_from(folders: list[Path]) -> bool:
    """Whether the background server starts from one of ``folders``."""
    try:
        state = json.loads(state_path().read_text(encoding="utf-8"))
        python = str(state.get("python") or "")
    except (OSError, ValueError):
        return False
    return bool(python) and is_inside(Path(python), folders)


async def _find(purge: bool) -> tuple[Plan, list[Fetched]]:
    """What goes, and what KT fetched that stays."""
    own, data = own_folders(), config_home()
    window = is_desktop_app() or (
        (package := package_install())
        and _DESKTOP_PACKAGE in (package.package, package.root.name.lower())
    )
    downloads, shared = await fetched(), is_shared()
    at_login = installed_from(own)
    homes = [one.home for one in at_login]
    # Paired workers that a page started run on in the background.
    beside = [one.start for one in places() if one.home not in homes]
    joined = started_from(own, [one for one in beside if one.running()])
    keeps = [one for one in downloads if not purge and (one.desks or shared)]
    plan = Plan(
        server=state_path().exists() if purge else _runs_from(own),
        starts=[*installed_from(own, ServerStart), *at_login, *joined],
        commands=own_commands(),
        runtime=runtime_parts(),
        window=[
            *(window_files(purge) if window else []),
            *([link_home()] if purge and link_home().exists() else []),
        ],
        cache=window_cache(purge) if window else [],
        remembers=window and not purge and window_remembers(),
        downloads=[one for one in downloads if one not in keeps],
        data=data if purge and data.exists() else None,
        copies=copies_with_work(data) if purge and data.exists() else [],
    )
    return plan, keeps


def _sized(title: str, path: Path | None) -> str:
    size = size_of(path) // _MB if path else 0
    return f"{title}  ({size} MB)" if size else title


def _going(plan: Plan) -> list[str]:
    """What goes, a line each."""
    lines = [say("the KT server, which runs in the background")] if plan.server else []
    for start in plan.starts:
        if isinstance(start, ServerStart):
            lines.append(say("the start of the KT server at login"))
        elif start.entries is not None and start.entries.read(start.name):
            lines.append(say("the start of worker {name} at login", name=start.worker))
        else:
            text = "worker {name}, which runs in the background"
            lines.append(say(text, name=start.worker))
    if plan.commands:
        names = ", ".join(path.stem for path in plan.commands)
        folder = plan.commands[0].parent
        lines.append(
            say("the commands {names} in {folder}", names=names, folder=folder)
        )
    lines += [_sized(say(one.title), one.folder) for one in plan.downloads]
    if plan.data:
        text = "all sessions, settings, keys and packages: {folder}"
        lines.append(_sized(say(text, folder=plan.data), plan.data))
    elif plan.runtime:
        size = sum(map(size_of, plan.runtime)) // _MB
        lines.append(f"{runtime_dir()}  ({size} MB)")
    if plan.cache:
        size = sum(map(size_of, plan.cache)) // _MB
        title = say("what the window of the app has cached")
        lines.append(f"{title}  ({size} MB)" if size else title)
    return [*lines, *map(str, plan.window)]


def _staying(plan: Plan, keeps: list[Fetched]) -> list[str]:
    """What stays, a line each."""
    text = "work of a creature that is nowhere else, on branch {branch}: {folder}"
    lines = [say(text, branch=one.own.branch, folder=one.root) for one in plan.copies]
    if plan.data is None and config_home().exists():
        text = "sessions, settings, keys and packages: {folder}"
        lines.append(say(text, folder=config_home()))
    if plan.remembers:
        lines.append(say("what the window of the app remembers, such as unsent text"))
    sessions = Path(here().sessions)
    if not sessions.is_relative_to(config_home()) and sessions.exists():
        lines.append(say("saved sessions: {folder}", folder=sessions))
    for one in keeps:
        text = "{what}, desktops of creatures in it: {count}"
        title = say(one.title)
        if one.desks:
            title = say(text, what=title, count=one.desks)
        lines.append(_sized(title, one.folder))
    return lines


def _listed(heading: str, lines: list[str]) -> None:
    if lines:
        print("\n".join([heading, *(f"  {line}" for line in lines)]))


def _confirm(question: str) -> bool:
    try:
        return input(question).strip().lower() in ("y", "yes")
    except EOFError:  # no terminal to answer from
        return False


def _delete(path: Path) -> None:
    try:
        is_folder = path.is_dir() and not path.is_symlink()
        shutil.rmtree(path) if is_folder else path.unlink(missing_ok=True)
    except OSError as exc:
        _failed(path, exc)


def _failed(what: object, error: object) -> None:
    text = "{what} could not be removed: {error}"
    print(say(text, what=what, error=error), file=sys.stderr)


def _leave_login(starts: list[LoginStart]) -> None:
    for start in starts:
        try:
            start.off()
            start.stop()
        except OSError as exc:
            _failed(start.title, exc)


async def _delete_downloads(plan: Plan) -> None:
    for one in plan.downloads:
        try:
            await one.remove()
        # a container or a system that cannot be reached must not keep the rest here
        except Exception as exc:
            _failed(say(one.title), exc)


def _remove(plan: Plan) -> None:
    _leave_login(plan.starts)
    try:
        for place in leave_path(plan.commands):
            print(say("Taken off your PATH: {place}", place=place))
    except OSError as exc:
        _failed(build_plan().target_dir, exc)
    asyncio.run(_delete_downloads(plan))
    if plan.data:
        forget_logins()
        plan.copies = take_back(plan.data)
    if is_inside(terminal_dir(), plan.files):
        unlist()
    if os.name != "nt":
        for path in [*plan.commands, *plan.files]:
            _delete(path)
        if (
            not plan.data
            and runtime_dir().is_dir()
            and not any(runtime_dir().iterdir())
        ):
            runtime_dir().rmdir()
    elif going := [*plan.commands, *plan.files]:
        folder = build_plan().target_dir
        remove_later(going, [runtime_dir(), folder, folder.parent])


def _last_steps(purge: bool) -> list[str]:
    """What removes the program itself, which something else than KT put here."""
    if package := package_install():
        source = package.leave_source_commands() if purge else []
        return [package.remove_command() or remove_there(package), *source]
    if not is_launcher_install():
        return [python_install().remove_command()]
    if not is_desktop_app():
        return []
    match sys.platform:
        case "win32":
            text = (
                "Windows Settings > Apps > Installed apps > KohakuTerrarium > Uninstall"
            )
        case "darwin":
            text = "Move KohakuTerrarium from Applications to the Trash"
        case _:
            text = "Delete the AppImage of KohakuTerrarium"
    return [say(text)]


def self_uninstall_cli(args: argparse.Namespace) -> int:
    """Remove what KT put here (``--purge``: also all sessions and settings)."""
    others = [described(one) for one in other_commands()]
    plan, keeps = asyncio.run(_find(args.purge))
    services, last = service_commands(), _last_steps(args.purge)
    _listed(say("This goes:"), _going(plan))
    _listed(
        say("This stays, and a KT you install later goes on with it:"),
        _staying(plan, keeps),
    )
    if not args.purge:
        print(say("To delete that too: {command}", command="kt self-uninstall --purge"))
    _listed(say("Another KT is still installed:"), others)
    if not args.yes and not _confirm(f"{say('Go on?')} [y/N] "):
        print(say("Nothing was removed."))
        return 1
    if plan.server and serve_stop_cli(argparse.Namespace(timeout=30)) != 0:
        print(say("Nothing was removed. Run this again once the server has ended."))
        return 1
    _remove(plan)
    _listed(
        say("A service of the system still starts KT. An administrator removes it:"),
        services,
    )
    if pids := still_open():
        text = "KT is still open (process {pids}). It goes on until it is closed."
        print(say(text, pids=", ".join(map(str, pids))))
    _listed(say("Last step, which removes KohakuTerrarium itself:"), last)
    if not last:
        print(say("KohakuTerrarium is removed."))
    if os.name == "nt" and plan.files:
        print(say("Its files are deleted in the background; this may take a minute."))
    return 0


__all__ = ["self_uninstall_cli"]
