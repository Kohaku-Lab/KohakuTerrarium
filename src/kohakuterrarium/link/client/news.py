"""Asking KT for what the agent has not read yet."""

import time
from collections.abc import Callable
from typing import Any

from kohakuterrarium.link.client.printing import remark, show_messages
from kohakuterrarium.link.client.program import still_there
from kohakuterrarium.link.client.seats import Place
from kohakuterrarium.link.client.server import LinkError, POLL_SECONDS, Unreachable
from kohakuterrarium.link.client.texts import LOOK_FIRST

# A command that waits gives up when KT is away for this long.
_GIVES_UP = 3600.0
# Without any waiting, the whole KT also returns events that wake nobody.
LOOK = 0.1


def _patiently(
    request: Callable[[], dict], until: float | None, process: int | None = None
) -> dict[str, Any]:
    """Repeat a request while KT is down or its session is closed, for an hour, or as long
    as the program with the id ``process`` runs. An hour in which the computer slept
    does not count.

    A KT that ends may answer 500 to what it cuts off; a second 500 in a row is a fault.
    """
    pause, told, before, waited = 2.0, bool(process), 0, 0.0
    while True:
        try:
            return request()
        except LinkError as exc:
            waits = isinstance(exc, Unreachable) or exc.status in (409, 502, 503, 504)
            waits = waits or (exc.status == 500 and before != 500)
            before = exc.status
            late = until is not None and time.time() + pause > until
            late = late or (not process and waited + pause > _GIVES_UP)
            if not waits or late or not still_there(process or 0):
                raise
            if not told:
                remark(f"{exc} Waiting for it.")
                told = True
        time.sleep(pause)
        waited += pause
        pause = min(pause * 1.5, 15.0)


def next_news(
    place: Place,
    cursor: dict,
    until: float | None,
    process: int | None = None,
    **about: bool,
) -> dict[str, Any]:
    """The news after ``cursor``. ``about`` tells KT more: with ``peek`` the agent does not
    read them by this, with ``stays`` somebody waits again when its turn is over."""
    place.still_listening()
    left = POLL_SECONDS if until is None else min(POLL_SECONDS, until - time.time())
    body = {"cursor": cursor, "timeout": max(0.0, left), **about}
    return _patiently(lambda: place.ask("wait", **body), until, process)


def wakes(message: dict[str, Any], only: list[str]) -> bool:
    if not only:
        return True
    where = f"#{message['channel']}" if message["channel"] else message["from"]
    names = [name.removeprefix("@") for name in only]
    # In the whole KT a sender is SESSION/CREATURE; the session alone will do.
    return where in names or where.partition("/")[0] in names


def hand_over(data: dict[str, Any], messages: list[dict], as_json: bool) -> None:
    """Print messages for the agent in the seat ``data``."""
    show_messages(messages, data["name"], as_json)
    asked = any(m["from"] == "user" and not m["channel"] for m in messages)
    if asked and not as_json:
        said = 'The user reads KT, not what you write here: kt-link send user "text"'
        remark(said, data.get("program", ""))
        if data.get("whole_kt"):
            remark(LOOK_FIRST, data.get("program", ""))


def unread(place: Place, **about: bool) -> tuple[list[dict], dict]:
    """What the agent has still not read, and the point after it."""
    data = place.load()
    body = {"cursor": data["cursor"], "timeout": LOOK, **about}
    news = _patiently(lambda: place.ask("wait", **body), None)
    seen = data.get("seen", [])
    return [m for m in news["messages"] if m["id"] not in seen], news["cursor"]


def has_unread(place: Place, only: list[str]) -> bool:
    """Whether the agent has still not read something that wakes it."""
    messages, _after = unread(place, stays=True, peek=True)
    return any(wakes(m, only) for m in messages)
