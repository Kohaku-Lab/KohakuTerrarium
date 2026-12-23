"""What a manager says about its list, and how the list is shown to it."""

from collections.abc import Callable, Iterable
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.manage.look import cut
from kohakuterrarium.studio.manage.record.work import WorkItem
from kohakuterrarium.studio.manage.targets import (
    find_running,
    session_name,
    session_path,
)

MANAGER_STATES = ("idea", "open", "waiting", "done", "dropped")
ITEMS_SHOWN = 40


def given_values(service: Any, given: dict[str, Any], home: str) -> dict[str, Any]:
    """The fields of an entry in the arguments of ``kt_work``, apart from ``wake``."""
    values = {key: str(given[key]) for key in ("what", "note") if key in given}
    if "state" in given:
        if given["state"] not in MANAGER_STATES:
            raise InvalidRequestError(f"'state' is one of {', '.join(MANAGER_STATES)}")
        values["state"] = given["state"]
    if "session" in given:
        session_id = find_running(service, str(given["session"]).strip())
        if session_id is None or session_id == home:
            raise InvalidRequestError(
                f"No running session {given['session']!r}. A saved one runs again "
                "when you write to it"
            )
        values["session"] = session_name(service, session_id)
        values["session_path"] = session_path(service, session_id)
    return values


def noted(item: WorkItem) -> dict[str, Any]:
    """What a change of ``item`` is in the record of what the manager did."""
    do = "finished" if item.state == "done" else "noted"
    return {"do": do, "item": item.id, "state": item.state, "text": item.what}


def work_lines(
    items: Iterable[WorkItem],
    states: dict[str, str],
    wakes: Callable[[dict[str, Any]], str] = str,
) -> list[str]:
    """The open entries of a list, one line each.

    ``states`` tells for a session file what its session does now; ``wakes`` puts
    the wake rule of an entry into words.
    """
    items = [item for item in items if item.is_open]
    lines = []
    for item in items[-ITEMS_SHOWN:]:
        line = f"- {item.id} [{item.state}] {cut(item.what)}"
        if item.source == "user":
            line += " (from the user)"
        if item.note:
            line += f" | {cut(item.note)}"
        if item.session_path:
            line += f" | session {item.session}: "
            line += states.get(item.session_path, "not running")
        if item.wake:
            line += f" | wakes you {wakes(item.wake)}"
        lines.append(line)
    if len(items) > ITEMS_SHOWN:
        lines.append(f"- {len(items) - ITEMS_SHOWN} older entries are left out")
    return lines


__all__ = ["ITEMS_SHOWN", "given_values", "noted", "work_lines"]
