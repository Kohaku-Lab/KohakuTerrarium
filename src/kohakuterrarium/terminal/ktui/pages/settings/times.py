"""What wakes a creature by itself, as rows of the Settings page, and its timed checks: set,
changed and taken away, on a local engine and on a session in a server alike.
"""

from typing import TYPE_CHECKING, Any

from kohakutui.ui import Picker

from kohakuterrarium.builtins.command_words.trigger import (
    next_text,
    time_text,
    trigger_kind,
    trigger_name,
)
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.modules.trigger.when import read_typed, typed_form
from kohakuterrarium.studio.sessions.creature.times import drop_check, set_check
from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.pages.settings.rows import Row
from kohakuterrarium.terminal.ktui.words import reason_of, say
from kohakuterrarium.terrarium.creature.ops import agent_triggers
from kohakuterrarium.terrarium.service.service import LocalTerrariumService

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import Entry, KtuiShell

ACTION = "time"


def triggers_of(entry: "Entry") -> list[dict[str, Any]]:
    """The triggers of a creature here, or as its server listed them."""
    listed = getattr(getattr(entry.agent, "trigger_manager", None), "rows", None)
    return agent_triggers(entry.agent) if listed is None else listed


def trigger_rows(entry: "Entry") -> list[Row]:
    """One row for each trigger; times and happenings can be changed."""
    rows = []
    for one in triggers_of(entry):
        name = trigger_name(one["trigger_id"], one["trigger_type"])
        kind = trigger_kind(one["trigger_type"])
        named = "" if name.startswith(kind) else name
        if time := one.get("time"):
            told = (named, next_text(one["next_at"]), one_line(one["prompt"], 200))
            label, action = time_text(time), f"{ACTION}:{one['trigger_id']}"
            detail = " · ".join(filter(None, told))
            rows.append(Row(label, detail, action=action, enter=say("change it")))
        else:
            state = say("waits" if one["running"] else "stopped")
            rows.append(Row(name, " · ".join([state, *([kind] if named else [])])))
    if getattr(entry.agent, "trigger_manager", None) is not None:
        add = say("+ add a timed check")
        rows.append(Row(add, action=f"{ACTION}:", enter=say("add one")))
    return rows


async def open_time(shell: "KtuiShell", entry: "Entry", name: str) -> None:
    """The form of a new timed check, or what can be done with the one called ``name``."""
    found = next((one for one in triggers_of(entry) if one["trigger_id"] == name), None)
    if found is None:
        await _form(shell, entry, "", "", "")
        return
    items = [
        {"label": say("edit"), "value": "edit"},
        {"label": say("delete"), "value": "delete"},
    ]
    title = one_line(f"{time_text(found['time'])} · {found['prompt']}", 100)
    match await shell.panel(Picker(items=items, title=title)):
        case "edit":
            await _form(shell, entry, name, typed_form(found["time"]), found["prompt"])
        case "delete":
            await _drop(shell, entry, name)
            shell.app.notify(say("Removed: {what}", what=title), "success")


async def _form(
    shell: "KtuiShell", entry: "Entry", name: str, when: str, prompt: str
) -> None:
    async def save(values: dict[str, str]) -> dict[str, str]:
        text = values["prompt"].strip()
        try:
            time, rest = read_typed(values["when"])
        except ConfigError:
            time, rest = {}, ""
        wrong = {} if time and not rest else {"when": say("is not a time")}
        if not text:
            wrong["prompt"] = say("needs a text")
        if wrong:
            return wrong
        try:
            await _set(shell, entry, time, text, name)
        except Exception as exc:
            return {"": one_line(reason_of(exc), 300)}
        shell.app.notify(f"{entry.view.name}: {time_text(time)}", "success")
        return {}

    await shell.forms.ask(
        say("Tell {name} something at set times", name=entry.view.name),
        [
            {
                "name": "when",
                "label": say("When"),
                "value": when or "every 30m",
                "hint": say(
                    "every 30m, every 2h, hourly 15, daily 09:00; on some days: "
                    "daily 09:00 on mon,thu; on a phone: when charging, when tag desk. "
                    "A time that comes while it works is left out, but not one of a day"
                ),
            },
            {
                "name": "prompt",
                "label": say("What it is told"),
                "value": prompt,
                "hint": say(
                    "for example: Read your rules again and check what you do against them"
                ),
            },
        ],
        save,
    )


async def _set(
    shell: "KtuiShell", entry: "Entry", when: dict[str, Any], prompt: str, name: str
) -> None:
    cid = entry.creature.creature_id
    if (server := getattr(shell.engine, "remote_service", None)) is not None:
        await server.set_check(cid, when, prompt, name)
        await entry.agent.load_state()
    else:
        await set_check(LocalTerrariumService(shell.engine), cid, when, prompt, name)


async def _drop(shell: "KtuiShell", entry: "Entry", name: str) -> None:
    cid = entry.creature.creature_id
    if (server := getattr(shell.engine, "remote_service", None)) is not None:
        await server.drop_check(cid, name)
        await entry.agent.load_state()
    else:
        await drop_check(LocalTerrariumService(shell.engine), cid, name)


__all__ = ["ACTION", "open_time", "trigger_rows"]
