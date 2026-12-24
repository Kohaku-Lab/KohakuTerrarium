"""Change a pearl of a creature that does not run, in the file of its session.

The creature finds the change when it runs again, and reads of it with its next message.
"""

from typing import Any

from kohakuterrarium.builtins.tools.canvas.page import page_fallback, page_spec
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.modules.output.widgets.service import state_fits
from kohakuterrarium.session.pearls.book import KeptVersion, saved_version
from kohakuterrarium.session.pearls.own import (
    OwnVersion,
    changed_version,
    restored_version,
)
from kohakuterrarium.session.pearls.read import (
    last_place,
    pearl_lists,
    shown_pearls,
)
from kohakuterrarium.session.pearls.record import EVENT_TYPE
from kohakuterrarium.session.pearls.told import leave_change


def change_saved_pearl(
    store: Any, agent: str, pearl_id: str, do: str, what: dict[str, Any]
) -> dict[str, Any]:
    """``save``, ``restore`` or set the ``state`` of a pearl (requires blocking).

    Returns the pearls of ``agent``. ``what`` is as for a running creature.
    """
    match do:
        case "save":
            newest = saved_version(store, agent, pearl_id)
            made = changed_version(store, agent, newest, **what)
            if made is not None:
                _add(store, agent, newest, made)
        case "restore":
            newest = saved_version(store, agent, pearl_id)
            made = restored_version(store, agent, newest, pearl_id, **what)
            _add(store, agent, newest, made)
        case "state":
            _set_state(store, agent, pearl_id, **what)
        case _:
            raise InvalidRequestError(f"This needs a running session: {do}")
    return pearl_lists(store, agent)


def _add(store: Any, agent: str, newest: KeptVersion | None, made: OwnVersion) -> None:
    record, place = made.record, last_place(store, agent)
    pearl_id = record["pearl_id"]
    if record["kind"] == "page":
        hosts = tuple(record["allowed_hosts"])
        html = made.content.decode("utf-8")
        patch = {
            "spec": page_spec(html, store, record["artifact"], record["data"], hosts),
            "title": record["title"],
            "fallback": page_fallback(record["title"]),
        }
        shown = {"widget_id": pearl_id, "patch": patch}
        store.append_event(agent, "widget_update", shown, **place)
    store.append_event(agent, EVENT_TYPE, record, **place)
    now = saved_version(store, agent, pearl_id)
    if newest is not None and now is not None:
        pair = (place["turn_index"], place["branch_id"]) if place else None
        leave_change(store, agent, newest, now, pair)


def _set_state(store: Any, agent: str, pearl_id: str, state: dict[str, Any]) -> None:
    """Merge ``state`` into what a page keeps, on every branch."""
    pearls = {pearl["pearl_id"]: pearl for pearl in shown_pearls(store, agent)}
    page = pearls.get(pearl_id)
    if page is None or page["kind"] != "page":
        raise NotFoundError("This page is not in the session.")
    merged = {**page["state"], **state}
    if not state_fits(merged):
        raise InvalidRequestError("A page cannot keep that much.")
    if merged != page["state"]:
        kept = {"widget_id": pearl_id, "state": merged}
        store.append_event(agent, "widget_state", kept)


__all__ = ["change_saved_pearl"]
