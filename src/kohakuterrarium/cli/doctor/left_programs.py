"""The part of ``kt doctor`` about programs that a KT that has ended left running."""

from kohakuterrarium.cli.words import say
from kohakuterrarium.core.jobs.left_kept import LeftOnDisk
from kohakuterrarium.utils.config_dir import saved_sessions_dirs

_WIDTH = 160


def program_lines() -> list[str]:
    """Each command with its creature and process ids; empty when nothing runs."""
    left = [
        one for place in saved_sessions_dirs() for one in LeftOnDisk(place).earlier()
    ]
    if not left:
        return []
    said = (
        "Commands of creatures left programs running, and KT has ended since. The next "
        "KT lists them under Jobs beside a conversation, where Stop ends one:"
    )
    return [
        say(said),
        *(_line(one.about, one.programs.traces().processes) for one in left),
    ]


def _line(about: dict[str, str], processes: dict[int, str]) -> str:
    command = " ".join(about["command"].split())
    if len(command) > _WIDTH:
        command = command[: _WIDTH - 1] + "…"
    pids = ", ".join(str(pid) for pid in sorted(processes))
    return f"     {command} ({about['creature']}, PID {pids})"


__all__ = ["program_lines"]
