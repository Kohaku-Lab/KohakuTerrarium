"""What a manager says about its list, and how the list is shown to it."""

from collections.abc import Callable, Iterable
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.manage.look import cut
from kohakuterrarium.studio.manage.record.work import WorkItem
from kohakuterrarium.studio.manage.views import SessionView, meant, sessions

MANAGER_STATES = ("idea", "open", "waiting", "done", "dropped")
ITEMS_SHOWN = 40


async def named_session(
    service: Any, args: dict[str, Any], home: str
) -> SessionView | None:
    """The running session in the arguments of ``kt_work``; None when they name none."""
    if args.get("session") in (None, ""):
        return None
    view = meant(await sessions(service), str(args["session"]).strip())
    if view is None or home in view.graphs:
        raise InvalidRequestError(
            f"No running session {args['session']!r}. A saved one runs again when you "
            "write to it"
        )
    return view


def given_values(given: dict[str, Any], session: SessionView | None) -> dict[str, Any]:
    """The fields of an entry in the arguments of ``kt_work``, apart from ``wake``."""
    values = {key: str(given[key]) for key in ("what", "note") if key in given}
    if "state" in given:
        if given["state"] not in MANAGER_STATES:
            raise InvalidRequestError(f"'state' is one of {', '.join(MANAGER_STATES)}")
        values["state"] = given["state"]
    if session is not None:
        values["session"], values["session_path"] = session.word, session.path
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


__all__ = ["ITEMS_SHOWN", "given_values", "named_session", "noted", "work_lines"]
