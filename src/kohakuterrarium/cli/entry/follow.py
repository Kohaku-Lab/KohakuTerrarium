"""What ktui asked for on its way out: another saved session, or a creature to start."""

import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from kohakuterrarium.terrarium.engine.cli.ktui_support import (
    take_next_creature,
    take_next_folder,
    take_next_in_server,
    take_next_session,
)
from kohakuterrarium.utils.deferred import deferred

resume_cli = deferred("kohakuterrarium.cli.resume:resume_cli")
go_on_in_server = deferred("kohakuterrarium.cli.resume_there:go_on_in_server")
run_agent_cli = deferred("kohakuterrarium.cli.run:run_agent_cli")


@contextmanager
def _working_in(folder: str) -> Iterator[None]:
    """Work in ``folder`` meanwhile; empty stays here."""
    here = Path.cwd()
    os.chdir(folder or here)
    try:
        yield
    finally:
        os.chdir(here)


def run_and_follow(
    start: Callable[[], int],
    *,
    llm: str | None = None,
    log_level: str = "INFO",
    log_stderr: str = "auto",
    io_mode: str = "ktui",
) -> int:
    """Run ``start``, then what the user chose inside ktui, until they leave.

    ``llm`` goes to resumed sessions only; a new creature uses its own model.
    """
    code = start()
    while True:
        if session := take_next_session():
            code = resume_cli(
                session,
                None,
                log_level,
                io_mode=io_mode,
                llm=llm,
                log_stderr=log_stderr,
            )
        elif session := take_next_in_server():
            code = go_on_in_server(session, llm)
        elif creature := take_next_creature():
            with _working_in(take_next_folder()):
                code = run_agent_cli(
                    creature,
                    log_level,
                    session="__auto__",
                    io_mode=io_mode,
                    log_stderr=log_stderr,
                )
        else:
            return code


__all__ = ["run_and_follow"]
