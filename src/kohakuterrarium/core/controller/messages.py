"""Capture completed assistant messages and emit round output events."""

from copy import deepcopy
from typing import Any

from kohakuterrarium.errors import ResponseStreamError, UnusableResponseError
from kohakuterrarium.llm.message import ContentPart, TextPart
from kohakuterrarium.llm.recovery.outage import passing_fault
from kohakuterrarium.modules.output.event import OutputEvent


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
    """Clear the captured assistant message and emit round start if routed.

    A request that is only sent again goes on with the round that it began.
    """
    controller._completed_assistant_message = None
    begun_at, controller.round_begun_at = controller.round_begun_at, None
    router = controller.output_router
    if router is not None and begun_at != len(controller.conversation):
        await router.emit(OutputEvent(type="assistant_round_start", payload={}))


def broken_off(error: BaseException) -> dict[str, str] | None:
    """The outcome of an answer whose text stays after ``error``; None to drop it."""
    if isinstance(error, (ResponseStreamError, UnusableResponseError)):
        return error.response_outcome if error.keep_text else None
    if passing_fault(error) is not None:
        return ResponseStreamError().response_outcome
    return None


async def record_incomplete_assistant(
    controller: Any, content: str, error: BaseException
) -> bool:
    """Retain the text of an answer that broke off; whether there was any."""
    outcome = broken_off(error)
    if not content.strip() or outcome is None:
        return False
    controller._completed_assistant_message = controller.conversation.append(
        "assistant", content, metadata={"response_outcome": outcome}
    )
    await end_assistant(controller)
    return True


async def end_assistant(controller: Any) -> None:
    """Emit a detached copy of the captured assistant message after post-hooks."""
    captured = controller._completed_assistant_message
    router = controller.output_router
    if captured is None or router is None:
        return
    message = deepcopy(captured.to_dict())
    if "response_outcome" in captured.metadata:
        message["metadata"] = {
            "response_outcome": deepcopy(captured.metadata["response_outcome"])
        }
    await router.emit(
        OutputEvent(type="assistant_message", payload={"message": message})
    )
