"""What an approval asks, in words such as ``Allow it to write recipes.html?``.

The page has the same sentences in ``widgets.js`` and ``touch.js`` of its locales.
"""

from collections.abc import Callable
from pathlib import PureWindowsPath
from typing import Any

from kohakuterrarium.utils.wording.language import english
from kohakuterrarium.utils.wording.signs import signs_shown

WRITE, CHANGE, COMMAND = "write {what}", "change {what}", "run a command"
ADD_CREATURE, ADD_CHANNEL = "add the creature {what}", "open the channel {what}"
# The tools that work on one file, and what they do with it.
_ON_FILES = {
    "write": WRITE,
    "edit": CHANGE,
    "multi_edit": CHANGE,
    "notebook_edit": CHANGE,
}
_COMMANDS = ("bash", "python")
# The arguments that a deed is named by.
NAMES = ("path", "name", "action", "channel")


def deed_of(tool: str, args: Any) -> tuple[str, str]:
    """What a call does and with what, as a sentence and its ``{what}``.

    ``args`` are those of an approval, ``{"name", "value"}`` each. Two empty strings
    when only the tool can be named.
    """
    given = {
        str(arg.get("name")): str(arg.get("value") or "")
        for arg in (args if isinstance(args, list) else ())
        if isinstance(arg, dict)
    }
    if tool in _COMMANDS:
        return COMMAND, ""
    if tool in _ON_FILES:
        # Reads the paths of every system.
        sentence, what = _ON_FILES[tool], PureWindowsPath(given.get("path", "")).name
    elif tool == "group_add_node":
        sentence, what = ADD_CREATURE, given.get("name", "")
    elif tool == "group_channel" and given.get("action") == "create":
        sentence, what = ADD_CHANNEL, given.get("channel", "")
    else:
        return "", ""
    return (sentence, what) if what else ("", "")


def approval_question(
    payload: dict[str, Any], say: Callable[..., str] = english
) -> str:
    """The question of an approval, in the language of ``say``."""
    tool, name = payload["tool"], payload.get("subagent") or ""
    sentence, what = deed_of(tool, payload.get("args"))
    place = signs_shown(payload.get("at") or "")
    if sentence:
        what = say(sentence, what=what)
        if place:
            what = say("{what} on {place}", what=what, place=place)
        if name:
            return say("Allow it to {what}? (sub-agent {name})", what=what, name=name)
        return say("Allow it to {what}?", what=what)
    if place:
        tool = f"{tool} ({place})"
    if name:
        return say("Allow tool: {tool}? (sub-agent {name})", tool=tool, name=name)
    return say("Allow tool: {tool}?", tool=tool)
