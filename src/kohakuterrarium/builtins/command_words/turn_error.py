"""How a terminal says that a turn failed."""

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.llm.deferred_provider import NO_MODEL_CHOSEN, NO_USABLE_MODEL
from kohakuterrarium.utils.language import system_language


def said_error(kind: str, error: str, setup: str = "kt setup") -> tuple[str, str]:
    """The heading and the text for a failed turn.

    Without a model it says what to do: ``setup`` is the command that connects one there.
    """
    if not error.startswith(NO_USABLE_MODEL):
        return kind, error
    say = Say(system_language())
    text = say(
        "Connect one with {command}, then send the message again. The conversation is kept.",
        command=setup,
    )
    reason = error.removeprefix(NO_USABLE_MODEL).partition(". Once ")[0].strip(": ")
    if reason and not reason.startswith(NO_MODEL_CHOSEN):
        text = f"{text}\n{reason}"
    return say("No model is connected"), text


__all__ = ["said_error"]
