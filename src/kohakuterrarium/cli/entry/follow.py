"""What ktui asked for on its way out: another saved session, or a creature to start."""

from collections.abc import Callable

from kohakuterrarium.cli.resume import resume_cli
from kohakuterrarium.cli.run import run_agent_cli
from kohakuterrarium.terrarium.engine.cli.ktui_support import (
    take_next_creature,
    take_next_session,
)


def run_and_follow(
    start: Callable[[], int],
    *,
    llm: str | None = None,
    log_level: str = "INFO",
    log_stderr: str = "auto",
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
                io_mode="ktui",
                llm=llm,
                log_stderr=log_stderr,
            )
        elif creature := take_next_creature():
            code = run_agent_cli(
                creature,
                log_level,
                session="__auto__",
                io_mode="ktui",
                log_stderr=log_stderr,
            )
        else:
            return code


__all__ = ["run_and_follow"]
