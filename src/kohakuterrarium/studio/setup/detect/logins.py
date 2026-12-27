"""Logins of other applications, without opening any of their files."""

import shutil

from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.studio.setup import installs
from kohakuterrarium.studio.setup.kept import kept_program
from kohakuterrarium.studio.setup.known_programs import PROGRAMS, Program
from kohakuterrarium.studio.setup.programs import (
    installed,
    signed_in,
)
from kohakuterrarium.studio.setup.detect.source import ELSEWHERE, Source
from kohakuterrarium.utils.platform.mobile_sandbox import is_mobile_profile


def find_logins() -> list[Source]:
    """One source per login file that exists."""
    return [
        Source(
            source,
            provider,
            path=login_consent.shown_path(source),
        )
        for source, provider in login_consent.SOURCES.items()
        if login_consent.found(source)
    ]


def find_programs() -> list[Source]:
    """Every program with a login of its own that a package can use.

    A program that is here is asked for its status; it answers without KT
    seeing the login.
    """
    return [_program(program) for program in PROGRAMS.values()]


def _program(program: Program) -> Source:
    kept = kept_program(program)
    known = None
    if shutil.which(program.command) is None:
        nowhere = kept is None and is_mobile_profile()
        detail = ELSEWHERE if nowhere else "absent"
    else:
        known = signed_in(program)
        detail = {True: "detail", None: "unknown", False: "signed_out"}[known]
    installs.note_signed_in(program.provider, known)
    return Source(
        "program",
        program.provider,
        package=program.package,
        detail=detail,
        installs=not installed(program),
        page=program.page,
        command=program.sign_in,
        kept=kept.view() if kept else None,
        values={"program": program.name, "command": program.sign_in},
    )


__all__ = ["find_logins", "find_programs"]
