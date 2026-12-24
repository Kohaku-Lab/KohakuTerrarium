"""Close the programs of a desk, except those that ask about unsaved work."""

import time
from pathlib import Path

CLOSE_S = 3.0
# After this no further tab is closed; those that are left stay.
TABS_S = 6.0
ASK_EVERY_S = 0.1
FRONT_S = 0.4
# they end the program they started when they are ended themselves
LAUNCHERS = frozenset({"py.exe", "pyw.exe", "uv.exe", "uvx.exe"})


def close_programs(api, desk) -> list[str]:
    """The titles of the windows that stay open, as the user has to answer there.

    A window that also holds something of the user stays, and only the creature's own
    tabs in it close; so does one the user may have opened. No program with a window
    is ended.
    """
    asked = _close_what_is_its_own(api, desk)
    _let_the_front_go(api, asked)
    until = time.monotonic() + CLOSE_S
    while (left := _still_there(api, desk, asked)) and time.monotonic() < until:
        time.sleep(ASK_EVERY_S)
    staying = [window for window in api.windows() if desk.is_own(window)]
    if not any(api.title(window) for window in staying):
        api.rebind_children()
        return []
    api.unbind_children()
    stay = with_what_they_started(api, {api.process_of(window) for window in staying})
    for process in api.children() - stay:
        api.end(process)
    for window in left:
        api.flash(window)
    return [api.title(window) for window in left]


def _close_what_is_its_own(api, desk) -> dict[int, set[tuple[int, ...]] | None]:
    """The windows that were asked to close, with their tabs if only those were."""
    asked: dict[int, set[tuple[int, ...]] | None] = {}
    until = time.monotonic() + TABS_S
    for window in {api.main_of(w) for w in api.windows() if desk.is_own(w)}:
        mine, is_all = desk.documents.own(window)
        if not (is_all and desk.is_to_close(window)):
            asked[window] = {document.key for document in mine}
            for document in mine:
                if time.monotonic() < until:
                    with desk.acting_on(window):
                        desk.documents.close(window, document)
        else:
            asked[window] = None
            with desk.acting_on(window):
                api.ask_to_close(window)
    return asked


def _let_the_front_go(api, asked) -> None:
    """Wait a moment while a window that was asked still has the front."""
    until = time.monotonic() + FRONT_S
    while api.main_of(api.front()) in asked and time.monotonic() < until:
        time.sleep(ASK_EVERY_S)


def _still_there(api, desk, asked) -> list[int]:
    """The windows with a title, and dialogs of them, that did not do what was asked."""
    return [
        window
        for window in api.windows()
        if (main := api.main_of(window)) in asked
        and api.title(window)
        and _is_open(desk, main, asked[main])
    ]


def _is_open(desk, window: int, tabs: set[tuple[int, ...]] | None) -> bool:
    if tabs is None:
        return True
    return any(desk.documents.is_open(window, key) for key in tabs)


def with_what_they_started(api, processes: set[int]) -> set[int]:
    """``processes`` and all that was started below them and still runs."""
    parents, found = api.parents(), set(processes)
    while more := {child for child, by in parents.items() if by in found} - found:
        found |= more
    return found


def with_their_launchers(api, processes: set[int]) -> set[int]:
    """``processes`` and the launchers of Python above them: a program does not outlive
    its launcher."""
    parents, found = api.parents(), set(processes)
    while (
        more := {
            parents[one]
            for one in found
            if one in parents and _is_launcher(Path(api.path(parents[one])))
        }
        - found
    ):
        found |= more
    return found


def _is_launcher(program: Path) -> bool:
    """Whether this is ``py``, ``uv``, or in the ``Scripts`` folder of a Python."""
    if program.name.lower() in LAUNCHERS:
        return True
    home = program.parent.parent
    return program.parent.name.lower() == "scripts" and any(
        (home / name).exists() for name in ("pyvenv.cfg", "python.exe")
    )
