"""The programs that KT installs itself, in its app on a phone: Claude Code, Antigravity."""

import asyncio
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.hosting.on_phone.installed import PhoneProgram, phone_program
from kohakuterrarium.hosting.on_phone.sign_in import SignIn
from kohakuterrarium.studio.setup.known_programs import PROGRAMS, Program

LOOK_SECONDS = 4

_sign_ins: dict[str, SignIn] = {}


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
    """How far the program is: ``kept`` as in the list, and ``sign_in`` or None.

    Raises:
        NotFoundError: KT does not install this program on this device.
    """
    kept = _known(provider)[1]
    asked = _sign_ins.get(provider)
    return {"kept": kept.view(), "sign_in": asked.view() if asked else None}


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


async def sign_in(provider: str) -> None:
    """Let the program ask for the login of the user, from the start."""
    program, kept = _known(provider)
    await end_sign_in(provider)
    asked = SignIn(program.sign_in, lambda: kept.note_sign_in(True))
    _sign_ins[provider] = asked
    asked.begin()


async def send_code(provider: str, code: str) -> None:
    """Hand the program the code that its page showed."""
    if asked := _sign_ins.get(provider):
        await asked.send(code)


async def end_sign_in(provider: str) -> None:
    """End the program that waits for a login, and forget how it went."""
    if asked := _sign_ins.pop(provider, None):
        await asked.stop()


def signed_out(program: Program) -> None:
    """The program said that it has no login; the next list asks for one."""
    if kept := kept_program(program):
        kept.note_sign_in(False)


__all__ = [
    "begin",
    "end_sign_in",
    "kept_program",
    "look_for_newer",
    "remove",
    "send_code",
    "sign_in",
    "signed_out",
    "stop",
    "view",
]
