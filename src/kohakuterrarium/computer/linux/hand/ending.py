"""End a script and what still works for it; the programs it opened stay open."""

import os
import signal
from pathlib import Path

PROC = Path("/proc")
INPUT, OUTPUT, ERRORS = 0, 1, 2


def end_script(script: int, command: list[str], with_window: set[int]) -> bool:
    """End the process ``script``, started as ``command``, and what works for it.

    A program stays, with all it started, when it has a window, was detached with
    ``setsid``, or runs in a sandbox such as flatpak's. What reads the output of such
    a program stays too, as the program would end without it. ``False`` when the
    script itself has become such a program.
    """
    # a shell becomes the program when that is all it has to run
    if script in with_window and _command(script) != command:
        return False
    ending, staying = [script], []
    for process in ending:
        # stopped first, so that it starts nothing more
        _tell(process, signal.SIGSTOP)
        for child in _children(process):
            stays = child in with_window or _is_apart(child, script)
            (staying if stays else ending).append(child)
    readers = readers_of(ending[1:], staying)
    for process in reversed(ending):
        _tell(process, signal.SIGCONT if process in readers else signal.SIGKILL)
    return True


def waits_for_window(script: int, with_window: set[int]) -> bool:
    """Whether all that ``script`` still waits for are programs with a window."""
    above = {process: numbers[0] for process, numbers in _all_numbers()}
    below: dict[int, list[int]] = {}
    for process, parent in above.items():
        below.setdefault(parent, []).append(process)
    ends, left = [], [script]
    while left:
        process = left.pop()
        if process in with_window or not below.get(process):
            ends.append(process)
        else:
            left += below[process]
    shown = [process for process in ends if process in with_window]
    others = set(ends) - set(shown)
    return bool(shown) and others <= readers_of(list(others), shown)


def _all_numbers() -> list[tuple[int, list[int]]]:
    listed = [int(path.name) for path in PROC.glob("[0-9]*")]
    said = [(process, _numbers(process)) for process in listed]
    return [(process, numbers) for process, numbers in said if numbers]


def readers_of(processes: list[int], staying: list[int]) -> set[int]:
    """Those of ``processes`` that read what ``staying`` say, also through others."""
    found: set[int] = set()
    said = {_pipe(process, end) for process in staying for end in (OUTPUT, ERRORS)}
    while more := {
        process
        for process in processes
        if process not in found and _pipe(process, INPUT) in said - {""}
    }:
        found |= more
        said |= {_pipe(process, end) for process in more for end in (OUTPUT, ERRORS)}
    return found


def _is_apart(process: int, script: int) -> bool:
    return _session(process) != _session(script) or _depth(process) > _depth(script)


def _children(parent: int) -> list[int]:
    listed = [int(path.name) for path in PROC.glob("[0-9]*")]
    return [process for process in listed if _numbers(process)[:1] == [parent]]


def _session(process: int) -> int:
    return (_numbers(process) or [0, 0, 0])[2]


def _numbers(process: int) -> list[int]:
    """The parent, the group and the session of a process; empty when it is gone."""
    said = _read(process, "stat").rpartition(b")")[2].split()
    return [int(number) for number in said[1:4]]


def _depth(process: int) -> int:
    """In how many process namespaces, one in the other, the process is."""
    lines = _read(process, "status").splitlines()
    return max(
        (len(line.split()) for line in lines if line[:6] == b"NSpid:"), default=0
    )


def _command(process: int) -> list[str]:
    said = _read(process, "cmdline").decode("utf-8", "surrogateescape")
    return said.split("\0")[:-1]


def _pipe(process: int, number: int) -> str:
    """The pipe one of the first three files of a process is, or nothing."""
    try:
        found = os.readlink(PROC / str(process) / "fd" / str(number))
    except OSError:
        return ""
    return found if found.startswith("pipe:") else ""


def _read(process: int, name: str) -> bytes:
    try:
        return (PROC / str(process) / name).read_bytes()
    except OSError:
        return b""


def _tell(process: int, what: signal.Signals) -> None:
    try:
        os.kill(process, what)
    except ProcessLookupError:
        pass
