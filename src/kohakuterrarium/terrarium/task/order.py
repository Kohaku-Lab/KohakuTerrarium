"""What a task is, before anything works on it."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TaskOrder:
    """What is to be done, and how long that may take.

    ``commands`` reads a text that begins with ``/`` as a command or skill.
    ``background_wait`` caps the wait while only background jobs are running;
    ``0`` ends the task with the first turn, ``inf`` sets no limit. ``None`` waits for
    all of them but servers that only wait for requests.
    """

    text: str
    timeout: float | None = None
    background_wait: float | None = None
    commands: bool = True


__all__ = ["TaskOrder"]
