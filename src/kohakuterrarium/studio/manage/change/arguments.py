"""Read the ``args`` of an action, and find whom and what they name."""

import asyncio
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.catalog import find_startable
from kohakuterrarium.studio.manage.know.settings.write.kinds import switch
from kohakuterrarium.studio.manage.views import SessionView


async def prepared(
    action: str, given: dict[str, Any], view: SessionView, reach: Reach
) -> dict[str, Any]:
    """The arguments as the action takes them, wherever it is carried out."""
    match action:
        case "rename":
            return {"name": text_of(given, "name")}
        case "model":
            return {"model": text_of(given, "model")}
        case "switch":
            return {"name": text_of(given, "name"), "on": _is_on(given.get("on"))}
        case "remove_creature":
            return {"with_its_team": bool(given.get("with_its_team"))}
        case "add_creature":
            kind = await asyncio.to_thread(
                find_startable, text_of(given, "with"), reach
            )
            if kind.is_team:
                raise InvalidRequestError(f"{kind.name} is a team; kt_start starts it")
            return {
                "name": text_of(given, "name", required=False) or kind.name,
                "ref": kind.ref,
                "listen": _names(given, "listen"),
                "send": _names(given, "send"),
            }
        case "channel":
            return _channel(given, view)
        case "wire":
            to = text_of(given, "to")
            if not given.get("remove"):
                return {"to": to}
            receiver = view.member(to)
            known_as = [receiver.name, receiver.id, to]
            return {"to": to, "remove": True, "known_as": known_as}
    return {}


def _channel(given: dict[str, Any], view: SessionView) -> dict[str, Any]:
    do = text_of(given, "do", required=False) or "create"
    if do not in ("create", "remove"):
        raise InvalidRequestError("args.do is 'create' or 'remove'")
    ready = {"name": text_of(given, "name").lstrip("#"), "do": do}
    ready["description"] = text_of(given, "description", required=False)
    for way in ("listen", "send"):
        found = [view.member(name) for name in _names(given, way)]
        ready[way] = [[one.id, one.graph_id] for one in found]
    return ready


def _is_on(given: Any) -> bool:
    try:
        return given is None or switch(given)
    except ValueError as exc:
        raise InvalidRequestError("args.on is true or false") from exc


def facts_of(action: str, ready: dict[str, Any]) -> dict[str, Any]:
    """What a page needs to tell a change in the words of its user."""
    match action:
        case "rename":
            return {"name": ready["name"]}
        case "model":
            return {"was": ready.get("was", ""), "now": ready["model"]}
        case "switch":
            return {"name": ready["name"], "on": ready["on"]}
        case "add_creature":
            return {"name": ready["name"]}
        case "channel":
            return {"name": ready["name"], "remove": ready["do"] == "remove"}
        case "wire":
            return {"name": ready["to"], "remove": bool(ready.get("remove"))}
    return {}


def text_of(args: dict[str, Any], name: str, *, required: bool = True) -> str:
    """The argument ``name`` as text."""
    value = str(args.get(name) or "").strip()
    if required and not value:
        raise InvalidRequestError(f"This action needs args.{name}")
    return value


def _names(args: dict[str, Any], key: str) -> list[str]:
    value = args.get(key) or []
    if isinstance(value, str):
        value = [value]
    return [str(name).lstrip("#") for name in value]


__all__ = ["facts_of", "prepared", "text_of"]
