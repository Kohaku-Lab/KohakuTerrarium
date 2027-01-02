"""The programs that KT installs itself, in its app on a phone: Claude Code, Antigravity."""

import asyncio
from typing import TYPE_CHECKING, Any

from starlette.websockets import WebSocket

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.hosting.on_phone.installed import PhoneProgram, phone_program
from kohakuterrarium.studio.setup.known_programs import PROGRAMS, Program
from kohakuterrarium.utils.deferred import deferred

if TYPE_CHECKING:
    from kohakuterrarium.studio.setup.sign_in_window import SignInWindow

sign_in_window = deferred("kohakuterrarium.studio.setup.sign_in_window:SignInWindow")

LOOK_SECONDS = 4

_windows: "dict[str, SignInWindow]" = {}


def kept_program(program: Program) -> PhoneProgram | None:
    """``program`` as KT keeps it on this device; None where the user installs it."""
    return phone_program(program.command)


def _known(provider: str) -> tuple[Program, PhoneProgram]:
    program = PROGRAMS.get(provider)
    kept = kept_program(program) if program else None
    if kept is None:
        raise NotFoundError(f"KT does not install {provider!r} here")
    return program, kept


def view(provider: str) -> dict[str, Any]:
    """How far the program is: ``kept`` as in the list, and whether it is ``signing_in``.

    Raises:
        NotFoundError: KT does not install this program on this device.
    """
    kept = _known(provider)[1]
    window = _windows.get(provider)
    return {"kept": kept.view(), "signing_in": bool(window and window.running)}


def is_at_work() -> bool:
    """Whether one of the programs is being installed, or waits for its login."""
    if any(window.running for window in _windows.values()):
        return True
    return any(kept.busy for kept in map(kept_program, PROGRAMS.values()) if kept)


async def look_for_newer(provider: str) -> None:
    """Ask the maker for a newer version, once a day; a slow answer comes with a later view."""
    await _known(provider)[1].look_for_newer(LOOK_SECONDS)


def begin(provider: str) -> None:
    """Install the program, bring it to its newest version, or go on with either."""
    _known(provider)[1].begin()


def stop(provider: str) -> None:
    """Break off the installation; the next one goes on where it was."""
    _known(provider)[1].stop()


async def remove(provider: str) -> None:
    """Delete the program from this device."""
    _, kept = _known(provider)
    await end_sign_in(provider)
    kept.stop()
    await asyncio.to_thread(kept.remove)


async def show_sign_in(provider: str, client: WebSocket) -> None:
    """Show ``client`` the terminal in which the program asks for its login.

    A program that asks already goes on where it is.
    """
    program, kept = _known(provider)
    window = _windows.get(provider)
    if window is None or not window.running:
        command = program.sign_in_here(kept.version)
        window = sign_in_window(command, lambda: kept.note_sign_in(True))
        _windows[provider] = window
        window.begin()
    await window.show(client)


async def end_sign_in(provider: str) -> None:
    """End the program that waits for a login."""
    if window := _windows.pop(provider, None):
        await window.stop()


def signed_out(program: Program) -> None:
    """The program said that it has no login; the next list asks for one."""
    if kept := kept_program(program):
        kept.note_sign_in(False)


__all__ = [
    "begin",
    "end_sign_in",
    "is_at_work",
    "kept_program",
    "look_for_newer",
    "remove",
    "show_sign_in",
    "signed_out",
    "stop",
    "view",
]
