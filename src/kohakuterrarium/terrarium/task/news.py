"""What happens beside the answer while nobody watches a creature, as plain data.

Each piece has its kind under ``news``: ``waiting`` and ``left`` with the ``jobs`` that
still run, ``outage``, ``returns``, ``question`` (in English, with its ``payload``),
``file`` and ``failed``.
"""

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.conversation.file_note import FILE_NOTE
from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.widgets.legacy import legacy_fallback
from kohakuterrarium.modules.tool.base import has_interactive_responder

if TYPE_CHECKING:
    from kohakuterrarium.core.agent import Agent

Tell = Callable[[dict[str, Any]], None]

_LONG = ("detail", "body")


class News(BaseOutputModule):
    """Tells the news of ``agent`` until :meth:`leave`; failed turns only with ``failures``."""

    def __init__(self, agent: "Agent", tell: Tell, *, failures: bool = False) -> None:
        super().__init__()
        self.agent = agent
        self._tell = tell
        self._failures = failures
        agent.output_router.add_secondary(self)

    def leave(self) -> None:
        self.agent.output_router.remove_secondary(self)

    async def write(self, content: str) -> None:
        pass

    async def write_stream(self, chunk: str) -> None:
        pass

    async def emit(self, event: OutputEvent) -> None:
        if event.interactive:
            question = legacy_fallback(event.type, event.payload)
            here = has_interactive_responder(self.agent.output_router)
            told = {"news": "question", "question": question, "answered": here}
            # What a reader needs to say it in their language.
            asked = {k: v for k, v in event.payload.items() if k not in _LONG}
            self._tell({**told, "payload": asked})
        await super().emit(event)

    def on_activity(self, activity_type: str, detail: str) -> None:
        self.on_activity_with_metadata(activity_type, detail, None)

    def on_activity_with_metadata(
        self, activity_type: str, detail: str, metadata: dict[str, Any] | None
    ) -> None:
        told = metadata or {}
        if activity_type == "service_outage" and told.get("outage"):
            self._tell({"news": "outage", "outage": told["outage"]})
        elif activity_type == FILE_NOTE:
            self._tell({"news": "file", "text": detail})
        elif activity_type == "processing_error":
            if told.get("returns_at"):
                self._tell({"news": "returns", "at": told["returns_at"]})
            if self._failures:
                why = {"error": str(told.get("error", "")), "text": detail}
                more = {name: told.get(name) for name in ("refusal", "waiting_off")}
                self._tell({"news": "failed", **why, **more})


__all__ = ["News", "Tell"]
