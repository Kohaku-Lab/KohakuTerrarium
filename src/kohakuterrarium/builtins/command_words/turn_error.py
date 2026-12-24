"""How a terminal says that a turn failed."""

import re
from datetime import datetime
from typing import Any

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.command_words.refused import said_in_result, said_refusal
from kohakuterrarium.llm.deferred_provider import NO_MODEL_CHOSEN, NO_USABLE_MODEL
from kohakuterrarium.llm.recovery.refusal import Refusal
from kohakuterrarium.utils.language import system_language
from kohakuterrarium.utils.template import values_of

# What a provider's library says without a connection.
_UNREACHED = "Connection error."
# What KT finds wrong with the settings of a creature.
_KNOWN = (
    "Model profile not found: {name}. Did you mean {names}?",
    "Model profile not found: {name}",
    "Sub-agent '{name}' sets `{key}` to {file}, which is not there; it runs without that text",
    "`{place}` sets {names}, without effect: commands get every environment variable and the temporary folder of the system",
    "Unknown built-in tool: '{name}'",
    "{place}: `{key}` is a key KT does not know; did you mean `{meant}`?",
    "{place}: `system_prompt_file` names {path}, which is not there",
)
_IN_FILE = re.compile(r"(?P<file>.+?\.ya?ml: )(?P<reason>.+)", re.DOTALL)


def said_reason(error: str, say: Say | None = None) -> str:
    """``error`` in the language of ``say``, else of the user, when it is a known one."""
    say = say or Say(system_language())
    for sentence in _KNOWN:
        if (values := values_of(sentence, error)) is not None:
            return say(sentence, **values)
    # one that names the file first
    if (named := _IN_FILE.fullmatch(error)) is not None:
        return named["file"] + said_reason(named["reason"], say)
    return error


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


__all__ = ["returns_line", "said_error", "said_reason", "said_subagent_error"]
