"""How a terminal says that a turn failed."""

from datetime import datetime
from typing import Any

from kohakuterrarium.builtins import tool_words
from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.command_words.refused import said_in_result, said_refusal
from kohakuterrarium.builtins.command_words.refused_tools import (
    said_title,
    said_tool_error,
)
from kohakuterrarium.core.config.words import translated
from kohakuterrarium.llm.deferred_provider import NO_MODEL_CHOSEN, NO_USABLE_MODEL
from kohakuterrarium.utils.refusal import Refusal, told_apart
from kohakuterrarium.utils.wording.language import system_language
from kohakuterrarium.utils.wording.template import values_of

# The type of the error of a compaction, and its heading.
NOT_COMPACTED = "CompactError"
_NOT_COMPACTED = "The conversation could not be compacted; it is unchanged"
_ALLOWS_MORE = "{command} allows more and takes the question up again."
GOES_ON = '"{title}" goes on beside the conversation.'
# What a provider's library says without a connection.
_UNREACHED = "Connection error."
# The one that names another model comes first: the short one fits it too.
_NO_SUCH_MODEL = (
    "Model profile not found: {name}. Did you mean {names}?",
    "Model profile not found: {name}",
)


def said_reason(error: str) -> str:
    """``error`` in the language of the user, when it is a known one."""
    for sentence in _NO_SUCH_MODEL:
        if (values := values_of(sentence, error)) is not None:
            return Say(system_language())(sentence, **values)
    said = translated(error)
    return said if said != error else said_tool_error(error, Say(system_language()))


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
    stop_parts: dict[str, Any] | None = None,
    onward: str = "/more",
) -> tuple[str, str]:
    """The heading and the text for a failed turn.

    Without a model it says what to do: ``setup`` is the command that connects one there.
    ``returns_at`` is when the model's service said that it answers again, ``refusal``
    what it said no to, and ``script`` whether nobody can go on with the conversation.
    ``onward`` is what goes on there beyond a limit that ``stop_parts`` tell of.
    """
    told = Refusal.of(refusal or {})
    if told is not None and not error.startswith(NO_USABLE_MODEL):
        title, text = said_refusal(told, Say(system_language()), setup, script)
        return title, f"{returns_line(returns_at)}\n{text}" if returns_at else text
    say = Say(system_language())
    if kind == NOT_COMPACTED:
        return say(_NOT_COMPACTED), said_tool_error(say(error), say)
    if error == _UNREACHED:
        return say("The service of the model cannot be reached"), kind or error
    if not error.startswith(NO_USABLE_MODEL):
        said = said_reason(error)
        if (stop_parts or {}).get("more"):
            title = say("Stopped")
            return title, f"{said}\n{say('{command} goes on.', command=onward)}"
        return kind, f"{said}\n{returns_line(returns_at)}" if returns_at else said
    text = say(
        "Connect one with {command}, then send the message again. The conversation is kept.",
        command=setup,
    )
    reason = error.removeprefix(NO_USABLE_MODEL).partition(". Once ")[0].strip(": ")
    if reason and not reason.startswith(NO_MODEL_CHOSEN):
        text = f"{text}\n{said_reason(reason)}"
    return say("No model is connected"), text


def beside_title(meta: dict[str, Any]) -> str:
    """What stands over everything that a side conversation (``/btw``) says."""
    return " · ".join(
        filter(None, ("btw", " ".join((meta.get("title") or "").split())))
    )


def beside_started(question: str) -> str:
    """That one works now: on ``question``, or on what its title says."""
    asked = " ".join(question.split())
    return f"› {asked}" if asked else Say(system_language())("running")


def said_beside(
    answer: str, ended: dict[str, Any], setup: str = "kt setup", onward: str = "/more"
) -> str:
    """How a side conversation ended: its ``answer``, and why there is no more of it.

    ``ended`` is what its end tells; ``onward`` allows more there beyond a limit.
    """
    error = str(ended.get("error") or "")
    if not error:
        return answer
    why = said_subagent_error(error)
    if why == error:
        why = said_error("", error, setup)[1]
        why = f"{why[:1].upper()}{why[1:]}"
    if (ended.get("stop_parts") or {}).get("more"):
        why = f"{why}\n{Say(system_language())(_ALLOWS_MORE, command=onward)}"
    return why if answer in ("", error) else f"{answer}\n\n{why}"


def said_subagent_error(text: str) -> str:
    """The error of a sub-agent, with a refusal of its model's service translated."""
    return said_in_result(text, Say(system_language()))


def said_service_error(text: str, tool: str = "") -> str:
    """An error of ``tool``, a search or an install, with a refusal in it translated.

    Before a sentence that KT itself wrote for a tool stands what it says to the user.
    """
    language = system_language()
    said = said_tool_error(text, Say(language), tool)
    if not tool or language == "en" or said != text:
        return said
    in_words = tool_words.said_error(text, tool, language)
    return f"{in_words}\n{text}" if in_words else text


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
