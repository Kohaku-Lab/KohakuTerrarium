"""How a terminal says that a turn failed."""

from datetime import datetime

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.llm.deferred_provider import NO_MODEL_CHOSEN, NO_USABLE_MODEL
from kohakuterrarium.utils.language import system_language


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
    if not error.startswith(NO_USABLE_MODEL):
        return kind, f"{error}\n{returns_line(returns_at)}" if returns_at else error
    say = Say(system_language())
    text = say(
        "Connect one with {command}, then send the message again. The conversation is kept.",
        command=setup,
    )
    reason = error.removeprefix(NO_USABLE_MODEL).partition(". Once ")[0].strip(": ")
    if reason and not reason.startswith(NO_MODEL_CHOSEN):
        text = f"{text}\n{reason}"
    return say("No model is connected"), text


__all__ = ["returns_line", "said_error"]
