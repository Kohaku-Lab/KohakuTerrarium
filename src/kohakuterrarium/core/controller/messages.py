"""Capture completed assistant messages and emit round output events."""

from copy import deepcopy
from typing import Any

from kohakuterrarium.errors import ResponseStreamError, UnusableResponseError
from kohakuterrarium.llm.message import ContentPart, TextPart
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
    """Clear the captured assistant message and emit round start if routed."""
    controller._completed_assistant_message = None
    router = controller.output_router
    if router is not None:
        await router.emit(OutputEvent(type="assistant_round_start", payload={}))


async def record_incomplete_assistant(
    controller: Any,
    content: str,
    error: ResponseStreamError | UnusableResponseError,
) -> None:
    """Retain the text of an answer that failed or that the turn may not use."""
    if not content or not error.keep_text:
        return
    controller._completed_assistant_message = controller.conversation.append(
        "assistant", content, metadata={"response_outcome": error.response_outcome}
    )
    await end_assistant(controller)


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
