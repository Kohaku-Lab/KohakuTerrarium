"""Close what the creature opened, except what asks about unsaved work."""

import time

CLOSE_S = 3.0
ASK_EVERY_S = 0.1


def close_programs(api, desk, owners) -> list[str]:
    """The titles of the windows that stay open, as the user has to answer there.

    Each window is closed by its own button, where a document that was never saved asks;
    a program that quits as a whole may close it unasked. One that runs because of the
    creature, and has nothing of the user and no such window left, quits after that.
    What its scripts left running without a window ends.
    """
    own = [w for w in desk.windows() if not w.users and w.main == w.id]
    whole = {
        process
        for process in owners.programs
        if api.app_of(api.path(process)) and not desk.holds_the_users(process)
    }
    boxes = {window.id: window for window in api.lookup({w.id for w in own})}
    asked = [w for w in own if w.id in boxes and api.ask_to_close(boxes[w.id])]
    _wait(desk, asked)
    keep = {window.process for window in _still_there(desk, asked)}
    for process in whole - keep:
        api.ask_to_quit(process)
    _wait(desk, [window for window in own if window.process not in keep])
    with_window = {window.process for window in api.windows() if window.layer == 0}
    for process in api.running():
        if api.session(process) in owners.sessions and not (
            with_window & set(api.lineage(process))
        ):
            api.end(process)
    return [window.title for window in _still_there(desk, own)]


def _still_there(desk, own) -> list:
    ids = {window.id for window in own}
    return [window for window in desk.windows() if window.id in ids]


def _wait(desk, own) -> None:
    """Give ``own`` the time to close."""
    until = time.monotonic() + CLOSE_S
    while _still_there(desk, own) and time.monotonic() < until:
        time.sleep(ASK_EVERY_S)
