"""What a creature of the user's own needs from the user, such as a login (``/studio``)."""

from typing import TYPE_CHECKING, Any

from kohakutui.ui import Picker, Prompt

from kohakuterrarium.terminal.ktui.around.kt import named
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

STATES = {"": "not given yet", "kt": "given", "environment": "set on this computer"}
KEPT = (
    "Kept on this computer with your API keys. It is not written into the files of the "
    "creature and is not shown in the conversation."
)


def needs_line(needs: list[dict[str, Any]]) -> str:
    """What is still to be given, else the names of all."""
    lacking = [one["name"] for one in needs if not one["given"]]
    if lacking:
        return say("Not given yet: {names}", names=say(", ").join(lacking))
    return say(", ").join(one["name"] for one in needs)


async def ask_for(shell: "KtuiShell", folder: str, needs: list[dict[str, Any]]) -> None:
    """Ask for one after the other of ``needs``, until all are given or esc."""
    at = f"/api/studio/raise/creatures/{named(folder)}/values"
    while True:
        items = [
            {
                "value": one["name"],
                "label": one["name"],
                "detail": say(STATES[one["given"]]),
            }
            for one in sorted(needs, key=lambda one: bool(one["given"]))
        ]
        title = say("What {name} needs from you", name=folder)
        picked = await shell.panel(Picker(items=items, title=title))
        if not picked:
            return
        one = next(one for one in needs if one["name"] == picked)
        value = await _value(shell, one)
        if value is None:
            continue
        given = await shell.kt.post(at, {"values": {one["name"]: value}})
        needs = given["needs"]
        if value and all(one["given"] for one in needs):
            shell.app.notify(say("It has everything it needs from you."), "success")
            return


async def _value(shell: "KtuiShell", one: dict[str, Any]) -> str | None:
    """What the user types for it; "" forgets the one given before, None leaves it."""
    if one["given"] == "kt":
        ways = [
            {"value": "change", "label": say("Change")},
            {"value": "forget", "label": say("Forget")},
        ]
        match await shell.panel(Picker(items=ways, title=one["name"])):
            case "change":
                pass
            case "forget":
                return ""
            case _:
                return None
    question = f"{one['name']}\n{say(KEPT)}"
    asked = Prompt(question=question, secret=one["secret"])
    return str(await shell.panel(asked) or "").strip() or None


__all__ = ["ask_for", "needs_line"]
