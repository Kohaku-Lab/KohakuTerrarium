"""Bind what a provider tells of its request to one main controller request."""

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, AsyncIterator

from kohakuterrarium.core.controller.drafts import CallReports
from kohakuterrarium.core.recovery.budget import picture_note, tell_note
from kohakuterrarium.core.recovery.silence import Request
from kohakuterrarium.llm.base import LLMProvider
from kohakuterrarium.llm.media.reference import session_media_scope
from kohakuterrarium.llm.recovery.recordings import RecordingRefused
from kohakuterrarium.llm.recovery.status import observe_model_recovery
from kohakuterrarium.llm.stream.signs import Again, Sign, observe_signs
from kohakuterrarium.llm.stream.tool_progress import observe_tool_call_progress
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.utils.limits import Limits, under


def _unheard(sign: Sign | Again) -> None:
    """Nobody follows how long this request takes."""


async def chat_with_recovery(
    llm: LLMProvider,
    output_router: OutputRouter | None,
    messages: list[dict],
    *,
    media_session_path: str | Path | None = None,
    limits: Limits | None = None,
    reports: CallReports | None = None,
    remake: Callable[[], Awaitable[list[dict]]] | None = None,
    asks: Callable[[], Request] | None = None,
    **kwargs: Any,
) -> AsyncIterator[str]:
    """Bind recovery observers, session media and limits to provider execution steps.

    ``remake`` makes the request anew once the model refused to hear or see a recording.
    ``asks`` opens the request at the ``SilenceDesk`` of its creature.
    """

    async def notify(payload: dict) -> None:
        if request is not None:
            request.hold(payload.get("phase") is not None)
        if output_router is not None:
            await output_router.emit(
                OutputEvent(type="model_recovery", surface="status", payload=payload)
            )

    async def report(progress: dict) -> None:
        begun()
        await reports.report(progress)

    def begun() -> None:
        if request is not None:
            request.begun()

    reports = reports or CallReports(output_router)
    with session_media_scope(media_session_path), under(limits):
        stream = llm.chat(messages, **kwargs)
    request = asks() if asks is not None else None
    try:
        while True:
            with (
                observe_model_recovery(notify),
                observe_tool_call_progress(report, reports.wants_text),
                observe_signs(request.sign if request is not None else _unheard),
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
            if chunk:
                begun()
            yield chunk
    finally:
        begun()
        with (
            observe_model_recovery(notify),
            session_media_scope(media_session_path),
            under(limits),
        ):
            reports.finish()
            close = getattr(stream, "aclose", None)
            if close is not None:
                await close()
