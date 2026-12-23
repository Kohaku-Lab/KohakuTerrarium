"""Logins of other applications, without opening any of their files."""

import shutil

from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.studio.setup.programs import (
    PROGRAMS,
    Program,
    installed,
    signed_in,
)
from kohakuterrarium.studio.setup.detect.source import Source


def find_logins() -> list[Source]:
    """One source per login file that exists."""
    return [
        Source(
            source,
            provider,
            path=login_consent.shown_path(source),
            needs_consent=not login_consent.allowed(source),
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
    if shutil.which(program.command) is None:
        detail = "absent"
    else:
        detail = {True: "detail", None: "unknown", False: "signed_out"}[
            signed_in(program)
        ]
    return Source(
        "program",
        program.provider,
        package=program.package,
        detail=detail,
        needs_consent=not installed(program),
        values={"program": program.name, "command": program.sign_in},
    )


__all__ = ["find_logins", "find_programs"]
