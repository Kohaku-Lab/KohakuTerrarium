"""``kt_set``: change a setting of KT because the user asked for it."""

import asyncio
import inspect
import json
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.manage.caller import Outcome, Reach
from kohakuterrarium.studio.manage.know import guide
from kohakuterrarium.studio.manage.know.settings.entry import Entry, Here
from kohakuterrarium.studio.manage.know.settings.show import NOT_YOURS, find, where
from kohakuterrarium.studio.manage.know.settings.write.kinds import Changed
from kohakuterrarium.studio.manage.point.point import has_page, ways_to_show

_PASS_ON = "Tell the user what it was, what it is now and how to change it back."


async def adjust(service: Any, reach: Reach, args: dict[str, Any]) -> Outcome:
    """Change the values of one group, or say where the user does it."""
    here = Here(service, reach)
    name = str(args.get("setting") or "").strip()
    if not name:
        raise InvalidRequestError("'setting' is a name from kt_look at='settings'")
    fitting = await asyncio.to_thread(find, here, name)
    if len(fitting) > 1:
        names = ", ".join(entry.id for entry in fitting)
        raise InvalidRequestError(f"{name!r} is a section; it has: {names}")
    entry = fitting[0]
    if entry.write is None or not entry.may_write(here):
        reason = NOT_YOURS if entry.write else entry.by_user
        return Outcome(f"{reason} {await _way(here, entry)}")
    values = args.get("values")
    if not isinstance(values, dict) or not values:
        takes = await asyncio.to_thread(entry.write.takes, here)
        listed = "\n".join(f"- {key}: {what}" for key, what in takes.items())
        raise InvalidRequestError(f"'values' is an object with any of:\n{listed}")
    if inspect.iscoroutinefunction(entry.write.write):
        changes = await entry.write.write(here, values)
    else:
        changes = await asyncio.to_thread(entry.write.write, here, values)
    if not changes:
        return Outcome("It is so already; nothing changed.")
    did = {
        "do": "set",
        "setting": entry.id,
        "text": "; ".join(change.text for change in changes),
        "changes": [{"name": c.name, "was": c.was, "now": c.now} for c in changes],
        "page": entry.page,
    }
    left = await entry.untouched(here)
    return Outcome("\n".join(_told(here, entry, changes, left)), did=did)


def _told(
    here: Here, entry: Entry, changes: list[Changed], left: list[str]
) -> list[str]:
    lines = [change.text for change in changes]
    lines += dict.fromkeys(change.note for change in changes if change.note)
    lines += [entry.write.holds, *left]
    for back in _together([change.back for change in changes if change.back]):
        values = json.dumps(back, ensure_ascii=False)
        lines.append(f"Back: kt_set(setting={entry.id!r}, values={values})")
    if address := entry.address(here):
        lines.append(f"The user changes it at [words]({address}).")
    lines.append(_PASS_ON)
    return lines


def _together(backs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The ways back in as few calls as possible."""
    calls: list[dict[str, Any]] = []
    for back in backs:
        for call in calls:
            if (joined := _joined(call, back)) is not None:
                call.update(joined)
                break
        else:
            calls.append(dict(back))
    return calls


def _joined(one: dict[str, Any], other: dict[str, Any]) -> dict[str, Any] | None:
    """Both in one object, or None where they say different things."""
    joined = dict(one)
    for key, value in other.items():
        there = joined.get(key, value)
        if there != value:
            if not isinstance(there, dict) or not isinstance(value, dict):
                return None
            if (value := _joined(there, value)) is None:
                return None
        joined[key] = value
    return joined


async def _way(here: Here, entry: Entry) -> str:
    """Where the user does it: what can be framed in their page, or every way there."""
    if has_page(here.service) and (ways := await ways_to_show(here, [entry])):
        return f"[words]({entry.address(here)}) opens it.\n\n{ways}"
    language = await asyncio.to_thread(guide.language_of_user, here.reach.user_id)
    table = await asyncio.to_thread(where, language, entry.guide)
    address = entry.address(here)
    link = f"Give them the link: [words]({address})" if address else "Say it in words."
    link += " You can also show it: kt_look(at='page'), then kt_point."
    return f"{link}\n\n{table}"


__all__ = ["adjust"]
