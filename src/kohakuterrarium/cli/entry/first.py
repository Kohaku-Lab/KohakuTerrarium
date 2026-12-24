"""The first session of a new install, in a terminal."""

import asyncio
import os
from pathlib import Path

from kohakuterrarium.studio.setup.flow import SetupFlow


def first_session(flow: SetupFlow) -> str:
    """Prepare the first session and return its creature, or an empty string.

    Empty means that setup is not due, or that a package has to be fetched
    first. ktui offers to connect a model inside the session.
    """
    if not flow.needed():
        return ""
    creature = asyncio.run(flow.first_creature())
    if creature:
        flow.begin()
        enter_first_folder(flow)
    return creature


def ready_session(flow: SetupFlow) -> str:
    """The same for a user who has just had the ready-made creatures installed."""
    if not flow.needed():
        return ""
    flow.take_ready_made()
    return first_session(flow)


def plain_session(flow: SetupFlow) -> str:
    """Prepare a session without any package and return its plain creature."""
    creature = asyncio.run(flow.choose_start("own"))
    flow.begin()
    enter_first_folder(flow)
    return creature


def enter_first_folder(flow: SetupFlow) -> Path:
    """Move to the practice folder when this one is no place to work in."""
    folder = flow.first_folder(Path.cwd())
    if folder != Path.cwd():
        folder.mkdir(parents=True, exist_ok=True)
        os.chdir(folder)
    return folder


__all__ = ["enter_first_folder", "first_session", "plain_session", "ready_session"]
