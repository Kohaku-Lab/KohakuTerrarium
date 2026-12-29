"""The Gems and Symbionts the user names in a channel from outside the team, and what
became of that, as the server tells it with the channels."""

from typing import TYPE_CHECKING, Any

from kohakuterrarium.studio.gems.words import trouble
from kohakuterrarium.terminal.ktui.around.gems.telling import when
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

_STATES = {
    "waits": "{name} has your message and is about to read it",
    "works": "{name} is working on it",
    "model": "{name} gets no answer from its model; KT asks again at {when}",
    "failed": "{name} could not answer: {error}; next try: {when}",
    "later": "{name} reads this at {when}",
    "away": "{name} is not connected and reads this once it is back",
    "silent": "{name} read this and wrote nothing here",
    "stopped": "{name} was stopped before it answered",
    "held": "{name} has answered; {machines} is away and gets that once it is back",
}


def outsiders(shell: "KtuiShell", channel: str) -> list[str]:
    """The names to call into ``channel``, without those a creature of the session has."""
    state = shell.chrome.rooms.states.get(channel) or {}
    members = {entry.creature.name for entry in shell.entries.values()}
    names = [str(one["name"]) for one in state.get("callable") or ()]
    return [name for name in names if name not in members]


def call_lines(state: dict[str, Any]) -> dict[str, list[str]]:
    """What stands under the messages of a channel in ``state``, by the message's id."""
    found: dict[str, list[str]] = {}
    for call in state.get("called") or ():
        if sentence := _STATES.get(call["state"]):
            failed, at = call.get("trouble"), call.get("at")
            line = say(
                sentence,
                name=call["name"],
                when=when(at) if at else "",
                error=trouble(failed) if failed else "",
                machines=", ".join(call.get("machines") or ()),
            )
            found.setdefault(str(call["message"]), []).append(line)
    return found


__all__ = ["call_lines", "outsiders"]
