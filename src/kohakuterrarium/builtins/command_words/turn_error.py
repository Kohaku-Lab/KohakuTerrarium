"""How a terminal says that a turn failed."""

import re
from datetime import datetime
from typing import Any

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.command_words.refused import said_in_result, said_refusal
from kohakuterrarium.builtins.command_words.refused_tools import (
    said_title,
    said_tool_error,
)
from kohakuterrarium.llm.deferred_provider import NO_MODEL_CHOSEN, NO_USABLE_MODEL
from kohakuterrarium.utils.language import system_language
from kohakuterrarium.utils.refusal import Refusal, told_apart
from kohakuterrarium.utils.template import values_of

# The type of the error of a compaction, and its heading.
NOT_COMPACTED = "CompactError"
_NOT_COMPACTED = "The conversation could not be compacted; it is unchanged"
# What a provider's library says without a connection.
_UNREACHED = "Connection error."
# What KT finds wrong with the settings of a creature.
_KNOWN = (
    "Model profile not found: {name}",
    "Unknown built-in tool: '{name}'",
    "The options of the tool '{name}' do not work: {reason}",
    "DeepSeek API key is not configured. Run: {command}",
    "Codex subscription is not connected. Run: {command}",
    "{place}: `{key}` is a key KT does not know; did you mean `{meant}`?",
    "{place}: `system_prompt_file` names {path}, which is not there",
)
_IN_FILE = re.compile(r"(?P<file>.+?\.ya?ml: )(?P<reason>.+)", re.DOTALL)


def said_reason(error: str, say: Say | None = None) -> str:
    """``error`` in the language of ``say``, else of the user, when it is a known one."""
    say = say or Say(system_language())
    for sentence in _KNOWN:
        if (values := values_of(sentence, error)) is not None:
            if "reason" in values:
                values["reason"] = said_reason(values["reason"], say)
            return say(sentence, **values)
    # one that names the file first
    if (named := _IN_FILE.fullmatch(error)) is not None:
        return named["file"] + said_reason(named["reason"], say)
    return said_tool_error(error, say)


def returns_line(returns_at: str) -> str:
    """When a model's service answers again, in the time of this machine."""
    at = datetime.fromisoformat(returns_at).astimezone()
    today = at.date() == datetime.now().astimezone().date()
    time = at.strftime("%H:%M" if today else "%Y-%m-%d %H:%M")
    return Say(system_language())("The service answers again at {time}.", time=time)


def said_error(
    kind: str,
    error: str,
    setup: str = "kt setup",
    returns_at: str | None = None,
    refusal: dict[str, Any] | None = None,
    script: bool = False,
) -> tuple[str, str]:
    """The heading and the text for a failed turn.

    Without a model it says what to do: ``setup`` is the command that connects one there.
    ``returns_at`` is when the model's service said that it answers again, ``refusal``
    what it said no to, and ``script`` whether nobody can go on with the conversation.
    """
    told = Refusal.of(refusal or {})
    if told is not None and not error.startswith(NO_USABLE_MODEL):
        title, text = said_refusal(told, Say(system_language()), setup, script)
        return title, f"{returns_line(returns_at)}\n{text}" if returns_at else text
    say = Say(system_language())
    if kind == NOT_COMPACTED:
        return say(_NOT_COMPACTED), said_tool_error(error, say)
    if error == _UNREACHED:
        return say("The service of the model cannot be reached"), kind or error
    if not error.startswith(NO_USABLE_MODEL):
        said = said_reason(error, say)
        return kind, f"{said}\n{returns_line(returns_at)}" if returns_at else said
    text = say(
        "Connect one with {command}, then send the message again. The conversation is kept.",
        command=setup,
    )
    reason = error.removeprefix(NO_USABLE_MODEL).partition(". Once ")[0].strip(": ")
    if reason and not reason.startswith(NO_MODEL_CHOSEN):
        text = f"{text}\n{said_reason(reason, say)}"
    return say("No model is connected"), text


def said_subagent_error(text: str) -> str:
    """The error of a sub-agent, with a refusal of its model's service translated."""
    return said_in_result(text, Say(system_language()))


def said_service_error(text: str, tool: str = "") -> str:
    """An error of ``tool``, a search or an install, with a refusal in it translated."""
    return said_tool_error(text, Say(system_language()), tool)


def said_in_short(text: str) -> str:
    """An error inside a sentence: of a refusal only what the service refused."""
    found = told_apart(text)
    if found is None:
        return text
    return said_title(found[0], Say(system_language()))


__all__ = [
    "returns_line",
    "said_error",
    "said_in_short",
    "said_reason",
    "said_service_error",
    "said_subagent_error",
]
