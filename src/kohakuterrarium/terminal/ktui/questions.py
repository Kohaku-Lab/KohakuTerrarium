"""The words of a question to the user, for every terminal."""

import re
from typing import Any

from kohakuterrarium.builtins.plugins.permgate.arguments import describe_args
from kohakuterrarium.builtins.plugins.permgate.asking import MINE
from kohakuterrarium.modules.output.questions.deeds import approval_question
from kohakuterrarium.modules.output.questions.model import as_text
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.wording.signs import signs_shown

# what the answers say, by the id of the option
_ANSWERS = {
    "allow_once": "Allow once",
    "allow_session": "Always allow {tool} in this session",
    "deny": "Deny",
    "never_ask": "Never ask again, in any conversation",
}
_NEVER_MINE = "Never ask again, in any of my conversations"
# a space that a sentence has for a name, where the name is Chinese words
_BETWEEN_HAN = re.compile(r"(?<=[\u4e00-\u9fff]) (?=[\u4e00-\u9fff])")
# what an answer for the session holds for when it is more than one tool
_FAMILIES = {
    "browser_*": "all browser tools",
    "computer_*": "all computer tools",
    "change_files": "changing files",
    "group_add_node": "adding creatures",
}
# what the arguments of a call are for the user, by the name the tool has for them
_ARGUMENTS = {
    "action": "action",
    "actions": "steps",
    "channel": "channel",
    "channels": "channels",
    "code": "code",
    "command": "command",
    "config_path": "creature",
    "content": "content",
    "creature_id": "creature",
    "description": "description",
    "edits": "changes",
    "files": "files",
    "machine": "machine",
    "message": "message",
    "model": "model",
    "name": "name",
    "new": "after",
    "old": "before",
    "path": "path",
    "pwd": "folder",
    "replace_all": "every occurrence",
    "run_in_background": "in the background",
    "steps": "steps",
    "task": "task",
    "timeout": "time limit",
    "title": "title",
    "url": "address",
}
# those that are only on or off
_SWITCHES = ("replace_all", "run_in_background")


def argument_name(name: str) -> str:
    """What an argument of a call is called; one that only a tool knows keeps its name."""
    return say(_ARGUMENTS[name]) if name in _ARGUMENTS else name


def said_args(args: list[dict[str, Any]]) -> str:
    """The arguments of a call, as ``shown_args`` gives them, one on each line."""
    return describe_args([_said_arg(arg) for arg in args], say)


def _said_arg(arg: dict[str, Any]) -> dict[str, Any]:
    name, value = arg["name"], arg["value"]
    if name in _SWITCHES and value in ("True", "False"):
        value = say("on" if value == "True" else "off")
    return {**arg, "name": argument_name(name), "value": value}


def is_approval(payload: dict[str, Any]) -> bool:
    """Whether the question is one of the plugin ``permgate``."""
    offered = payload.get("options") or []
    return bool(payload.get("tool")) and any(
        option.get("id") == "allow_once" for option in offered
    )


def said_prompt(payload: dict[str, Any]) -> str:
    """The question; what a plugin asks says it itself."""
    if payload.get("question_id"):
        return as_text(payload, say)
    if not is_approval(payload):
        return str(payload.get("prompt") or "")
    return approval_question(payload, say)


def said_options(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """The answers it offers; those of another kind of question as they are."""
    options = list(payload.get("options") or [])
    if not is_approval(payload):
        return options
    return [_said_option(payload, option) for option in options]


def _said_option(payload: dict[str, Any], option: dict[str, Any]) -> dict[str, Any]:
    sentence = _ANSWERS.get(option.get("id"))
    tool = payload["tool"]
    if option.get("id") == "allow_session":
        tool = payload.get("always") or tool
        tool = say(_FAMILIES[tool]) if tool in _FAMILIES else tool
        if payload.get("subagent"):
            sentence = "Always allow {tool} in this run"
        if at := payload.get("at"):
            tool = f"{tool} ({signs_shown(at)})"
    if option.get("reach") == MINE:
        sentence = _NEVER_MINE
    if not sentence:
        return option
    return {**option, "label": _BETWEEN_HAN.sub("", say(sentence, tool=tool))}


__all__ = [
    "argument_name",
    "is_approval",
    "said_args",
    "said_options",
    "said_prompt",
]
