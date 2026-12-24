"""Bind upstream recovery notifications to one main controller request."""

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, AsyncIterator

from kohakuterrarium.core.agent.turn.budget_recovery import picture_note, tell_note
from kohakuterrarium.core.controller.drafts import CallReports
from kohakuterrarium.llm.base import LLMProvider
from kohakuterrarium.llm.media.reference import session_media_scope
from kohakuterrarium.llm.recovery.recordings import RecordingRefused
from kohakuterrarium.llm.recovery.status import observe_model_recovery
from kohakuterrarium.llm.stream.tool_progress import observe_tool_call_progress
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.utils.limits import Limits, under


async def chat_with_recovery(
    llm: LLMProvider,
    output_router: OutputRouter | None,
    messages: list[dict],
    *,
    media_session_path: str | Path | None = None,
    limits: Limits | None = None,
    reports: CallReports | None = None,
    remake: Callable[[], Awaitable[list[dict]]] | None = None,
    **kwargs: Any,
) -> AsyncIterator[str]:
    """Bind recovery observers, session media and limits to provider execution steps.

    ``remake`` makes the request anew once the model refused to hear or see a recording.
    """

    async def notify(payload: dict) -> None:
        if output_router is not None:
            await output_router.emit(
                OutputEvent(type="model_recovery", surface="status", payload=payload)
            )

    reports = reports or CallReports(output_router)
    with session_media_scope(media_session_path), under(limits):
        stream = llm.chat(messages, **kwargs)
    try:
        while True:
            with (
                observe_model_recovery(notify),
                observe_tool_call_progress(reports.report, reports.wants_text),
                session_media_scope(media_session_path),
                under(limits),
            ):
                try:
                    chunk = await anext(stream)
                except StopAsyncIteration:
                    return
                except RecordingRefused as refused:
                    if remake is None:
                        raise refused.__cause__ or refused
                    if output_router is not None:
                        note = picture_note(llm, refused.count, refused.said)
                        tell_note(output_router, note)
                    stream = llm.chat(await remake(), **kwargs)
                    continue
            yield chunk
    finally:
        with (
            observe_model_recovery(notify),
            session_media_scope(media_session_path),
            under(limits),
        ):
            reports.finish()
            close = getattr(stream, "aclose", None)
            if close is not None:
                await close()
