"""How a terminal says that a turn failed."""

from datetime import datetime

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.core.config.words import translated
from kohakuterrarium.llm.deferred_provider import NO_MODEL_CHOSEN, NO_USABLE_MODEL
from kohakuterrarium.utils.language import system_language
from kohakuterrarium.utils.template import values_of

# What a provider's library says without a connection.
_UNREACHED = "Connection error."
_NO_SUCH_MODEL = "Model profile not found: {name}"


def said_reason(error: str) -> str:
    """``error`` in the language of the user, when it is a known one."""
    if (values := values_of(_NO_SUCH_MODEL, error)) is not None:
        return Say(system_language())(_NO_SUCH_MODEL, **values)
    return translated(error)


def returns_line(returns_at: str) -> str:
    """When a model's service answers again, in the time of this machine."""
    at = datetime.fromisoformat(returns_at).astimezone()
    today = at.date() == datetime.now().astimezone().date()
    time = at.strftime("%H:%M" if today else "%Y-%m-%d %H:%M")
    return Say(system_language())("The service answers again at {time}.", time=time)


def said_error(
    kind: str, error: str, setup: str = "kt setup", returns_at: str | None = None
) -> tuple[str, str]:
    """The heading and the text for a failed turn.

    Without a model it says what to do: ``setup`` is the command that connects one there.
    ``returns_at`` is when the model's service said that it answers again.
    """
    say = Say(system_language())
    if error == _UNREACHED:
        return say("The service of the model cannot be reached"), kind or error
    if not error.startswith(NO_USABLE_MODEL):
        said = said_reason(error)
        return kind, f"{said}\n{returns_line(returns_at)}" if returns_at else said
    text = say(
        "Connect one with {command}, then send the message again. The conversation is kept.",
        command=setup,
    )
    reason = error.removeprefix(NO_USABLE_MODEL).partition(". Once ")[0].strip(": ")
    if reason and not reason.startswith(NO_MODEL_CHOSEN):
        text = f"{text}\n{said_reason(reason)}"
    return say("No model is connected"), text


__all__ = ["returns_line", "said_error", "said_reason"]
