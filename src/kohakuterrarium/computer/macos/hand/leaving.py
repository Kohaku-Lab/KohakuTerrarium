"""Close what the creature opened, except what asks about unsaved work."""

import time

CLOSE_S = 3.0
ASK_EVERY_S = 0.1


def close_programs(api, desk, owners) -> list[str]:
    """The titles of the windows that stay open, as the user has to answer there.

    A program that runs because of the creature, and has nothing of the user, is asked
    to quit as a whole; in any other one only the creature's own windows are closed.
    What its scripts left running without a window ends.
    """
    own = [w for w in desk.windows() if not w.users and w.main == w.id]
    whole = {
        process
        for process in owners.programs
        if api.app_of(api.path(process)) and not desk.holds_the_users(process)
    }
    asked = {process for process in whole if api.ask_to_quit(process)}
    boxes = {window.id: window for window in api.lookup({w.id for w in own})}
    for window in own:
        if window.process not in asked and window.id in boxes:
            api.ask_to_close(boxes[window.id])
    until = time.monotonic() + CLOSE_S
    while (left := _still_there(desk, own)) and time.monotonic() < until:
        time.sleep(ASK_EVERY_S)
    with_window = {window.process for window in api.windows() if window.layer == 0}
    for process in api.running():
        if api.session(process) in owners.sessions and not (
            with_window & set(api.lineage(process))
        ):
            api.end(process)
    return left


def _still_there(desk, own) -> list[str]:
    ids = {window.id for window in own}
    return [window.title for window in desk.windows() if window.id in ids]
