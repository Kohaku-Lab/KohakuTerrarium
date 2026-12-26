"""The list of a Gems: what it has to do, which the user edits as it does itself."""

from typing import TYPE_CHECKING, Any

from kohakutui.ui import Picker, Prompt

from kohakuterrarium.builtins.command_words.trigger import time_text
from kohakuterrarium.terminal.ktui.around.gems.telling import when
from kohakuterrarium.terminal.ktui.around.kt import named
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.days import LAST, WEEKDAYS, Day

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

ADD = "add"
OPEN = {"waiting": "Under way", "open": "Not started", "idea": "Idea"}
_RULES = {"daily": "Every day {time}", "weekdays": "Weekdays {time}"}
_NAMES = {
    "mon": "Monday",
    "tue": "Tuesday",
    "wed": "Wednesday",
    "thu": "Thursday",
    "fri": "Friday",
    "sat": "Saturday",
    "sun": "Sunday",
}


async def keep(shell: "KtuiShell", name: str, at: str) -> None:
    """Shows the list at ``at`` until it is closed: add to it, finish or remove an entry."""
    kt, title = shell.kt, say("The list of {name}", name=name)
    while True:
        items = {item["id"]: item for item in await kt.get(at)}
        rows = [
            {"label": item["what"], "detail": _about(item), "value": item["id"]}
            for item in items.values()
            if item["state"] in OPEN
        ]
        rows.append({"label": say("+ Give it something to do"), "value": ADD})
        picked = await shell.panel(Picker(items=rows, title=title, max_visible=12))
        if not picked:
            return
        if picked != ADD:
            await _change(shell, items[str(picked)], at)
            continue
        said = await shell.panel(Prompt(question=say("What shall it do?")))
        if said and str(said).strip():
            await kt.post(at, {"what": str(said).strip()})
            soon = say("{name} begins it within a minute or two.", name=name)
            shell.app.notify(soon, "success")


async def _change(shell: "KtuiShell", item: dict[str, Any], at: str) -> None:
    kt, one = shell.kt, f"{at}/{named(item['id'])}"
    rows = [
        {"label": say("Mark as finished"), "value": "done"},
        {"label": say("Change its words"), "value": "words"},
        {"label": say("Remove"), "value": "remove"},
    ]
    match await shell.panel(Picker(items=rows, title=item["what"])):
        case "done":
            await kt.patch(one, {"state": "done"})
        case "remove":
            await kt.delete(one)
        case "words":
            asked = Prompt(question=say("What shall it do?"), value=item["what"])
            said = await shell.panel(asked)
            if said and str(said).strip():
                await kt.patch(one, {"what": str(said).strip()})


def _about(item: dict[str, Any]) -> str:
    parts = [say(OPEN[item["state"]]), _rule(item), item.get("note") or ""]
    if item["source"] == "user":
        parts.insert(1, say("from you"))
    return " · ".join(filter(None, parts))


def _rule(item: dict[str, Any]) -> str:
    """When the entry wakes it."""
    rule = item.get("wake")
    if not rule:
        return ""
    if rule["kind"] == "happening":
        return time_text(rule)
    if rule["kind"] == "once":
        return when(rule["at"])
    if known := _RULES.get(rule["kind"]):
        return say(known, time=rule["at"])
    days = rule.get("days") or [WEEKDAYS[rule.get("day", 0)]]
    week = [say(_NAMES[day]) for day in days if day in _NAMES]
    month = [_day_of_month(day) for day in days if day not in _NAMES]
    parts = []
    if week:
        parts.append(say("Every {days}", days=say(", ").join(week)))
    if month:
        parts.append(say("Every month on {days}", days=say(", ").join(month)))
    return f"{' · '.join(parts)} {rule['at']}"


def _day_of_month(day: Day) -> str:
    return say("the last day") if day == LAST else say("day {n}", n=day)


__all__ = ["keep"]
