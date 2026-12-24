"""Close the programs of a desk, except those that ask about unsaved work."""

import time

CLOSE_S = 3.0
ASK_EVERY_S = 0.1


def close_programs(api, desk) -> list[str]:
    """The titles of the windows that stay open, as the user has to answer there."""
    main = {api.main_of(w) for w in api.windows() if desk.is_own(w)}
    for window in main:
        api.ask_to_close(window)
    until = time.monotonic() + CLOSE_S
    while (left := _own_windows(api, desk)) and time.monotonic() < until:
        time.sleep(ASK_EVERY_S)
    if not left:
        return []
    api.unbind_children()
    stay = with_what_they_started(api, {api.process_of(window) for window in left})
    for process in api.children() - stay:
        api.end(process)
    for window in left:
        api.flash(window)
    return [api.title(window) for window in left]


def _own_windows(api, desk) -> list[int]:
    return [w for w in api.windows() if desk.is_own(w) and api.title(w)]


def with_what_they_started(api, processes: set[int]) -> set[int]:
    """``processes`` and all that was started below them and still runs."""
    parents, found = api.parents(), set(processes)
    while more := {child for child, by in parents.items() if by in found} - found:
        found |= more
    return found
