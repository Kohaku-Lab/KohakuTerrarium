"""The words of a question to the user, for every terminal."""

from typing import Any

from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.modules.output.questions.model import as_text

_ALLOW = "Allow tool: {tool}?"
_ALLOW_SUB = "Allow tool: {tool}? (sub-agent {name})"
# what the answers say, by the id of the option
_ANSWERS = {
    "allow_once": "Allow once",
    "allow_session": "Always allow {tool} in this session",
    "deny": "Deny",
    "never_ask": "Allow everything, never ask again",
}
# what an answer for the session holds for when it is more than one tool
_FAMILIES = {"browser_*": "all browser tools", "computer_*": "all computer tools"}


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
    by = payload.get("subagent") or ""
    return say(_ALLOW_SUB if by else _ALLOW, tool=payload["tool"], name=by)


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
    return {**option, "label": say(sentence, tool=tool)} if sentence else option


__all__ = ["is_approval", "said_options", "said_prompt"]
