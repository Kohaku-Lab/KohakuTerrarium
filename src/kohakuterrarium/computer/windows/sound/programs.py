"""What the programs of a desk play, without anything else on the same Windows."""

from collections.abc import Callable
from functools import partial

from kohakuterrarium.computer.sound.mixing import Mixed
from kohakuterrarium.computer.windows.sound.loopback import of_program

Programs = Callable[[], set[int]]
Parents = Callable[[], dict[int, int]]


def heard_with(
    chosen: set[int], running: set[int], parents: dict[int, int]
) -> set[int]:
    """Which processes to record, so that each of ``running`` is heard once.

    Windows gives a process together with those it started itself, also once it has
    ended, and not with those that these started. ``chosen`` are recorded already.
    """
    needed = {one for one in chosen if one in running or _plays_on(one, parents)}
    for one in sorted(running, key=lambda one: _depth(one, running, parents)):
        if one not in needed and parents.get(one) not in needed:
            needed.add(one)
    return needed


def _plays_on(process: int, parents: dict[int, int]) -> bool:
    """Whether it has ended, and one that it started has not."""
    return process not in parents and process in parents.values()


def _depth(process: int, running: set[int], parents: dict[int, int]) -> int:
    depth, seen = 0, {process}
    while (process := parents.get(process, 0)) in running and process not in seen:
        seen.add(process)
        depth += 1
    return depth


def of_the_programs(running: Programs, parents: Parents) -> Mixed:
    """The ``Source`` of all ``running`` programs, those too that start meanwhile."""
    needed = partial(_needed, running, parents)
    return Mixed(needed, of_program)


def _needed(running: Programs, parents: Parents, chosen: set[int]) -> set[int]:
    return heard_with(chosen, running(), parents())


__all__ = ["heard_with", "of_the_programs"]
