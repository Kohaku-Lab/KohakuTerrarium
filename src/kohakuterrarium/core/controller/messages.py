"""The message of an answer, and what the outputs hear of a round."""

from copy import deepcopy
from typing import Any

from kohakuterrarium.errors import ResponseStreamError, UnusableResponseError
from kohakuterrarium.llm.message import (
    ContentPart,
    Message,
    TextPart,
    create_message,
)
from kohakuterrarium.llm.recovery.outage import passing_fault
from kohakuterrarium.modules.output.event import OutputEvent

# The outcome of an answer that nobody has confirmed as whole.
_UNCONFIRMED = ResponseStreamError().response_outcome
# What the metadata of an answer say that somebody stopped in the middle.
STOPPED = "stopped"
_TOLD = ("response_outcome", STOPPED)


def _merge_text_and_parts(
    text: str, structured_parts: list[ContentPart]
) -> str | list[ContentPart]:
    """Combine streamed text with structured parts (text-first list)."""
    if not structured_parts:
        return text
    merged: list[ContentPart] = []
    if text:
        merged.append(TextPart(text=text))
    merged.extend(structured_parts)
    return merged


async def begin_assistant(controller: Any) -> None:
    """Emit round start if routed.

    A request that is only sent again goes on with the round that it began.
    """
    begun_at, controller.round_begun_at = controller.round_begun_at, None
    router = controller.output_router
    if router is not None and begun_at != len(controller.conversation):
        await router.emit(OutputEvent(type="assistant_round_start", payload={}))


def broken_off(error: BaseException, *, goes_on: bool = False) -> dict[str, str] | None:
    """The outcome of an answer whose text stays after ``error``; None to drop it.

    ``goes_on``: another key of the provider may answer in place of the one refused.
    """
    if isinstance(error, (ResponseStreamError, UnusableResponseError)):
        return error.response_outcome if error.keep_text else None
    if goes_on or passing_fault(error) is not None:
        return _UNCONFIRMED
    return None


def incomplete_assistant(
    content: str,
    error: BaseException,
    *,
    called: bool = False,
    goes_on: bool = False,
) -> Message | None:
    """What stays of an answer that broke off with ``error``, if anything does.

    One of whose calls has begun (``called``) stays after every error.
    """
    outcome = broken_off(error, goes_on=goes_on)
    if outcome is None and called:
        outcome = getattr(error, "response_outcome", _UNCONFIRMED)
    if not content.strip() or outcome is None:
        return None
    return create_message("assistant", content, metadata={"response_outcome": outcome})


async def end_assistant(controller: Any) -> None:
    """Emit a detached copy of the message of the answer after post-hooks."""
    captured = controller.answer
    router = controller.output_router
    if captured is None or router is None:
        return
    message = deepcopy(captured.to_dict())
    told = {k: v for k, v in captured.metadata.items() if k in _TOLD}
    if told:
        message["metadata"] = deepcopy(told)
    await router.emit(
        OutputEvent(type="assistant_message", payload={"message": message})
    )
