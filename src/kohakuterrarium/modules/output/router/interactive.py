"""Interactive bus methods for :class:`OutputRouter`.

Interactive replies are keyed by event ID and use first-reply-wins semantics.
The implementation lives on the router's :class:`WidgetService`; these are the
stable router-level entry points.
"""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.modules.output.event import OutputEvent, UIReply


class OutputRouterInteractiveMixin:
    """Add interactive event waiting and renderer reply submission to a router."""

    _attended = False
    _attended_nearby: Callable[[], bool] | None = None
    _answered_from_afar: Callable[[], bool] | None = None

    @property
    def attended(self) -> bool:
        """Whether a person can answer here: an output that takes answers is or was
        attached, a question was answered, or a person is nearby. It stays true
        when a client leaves."""
        if not self._attended and self._attended_nearby is not None:
            self._attended = self._attended_nearby()
        return self._attended

    @property
    def attended_directly(self) -> bool:
        """:attr:`attended` without looking nearby."""
        return self._attended

    def look_nearby(self, attended: Callable[[], bool]) -> None:
        """Ask ``attended`` too, while nobody has been here."""
        self._attended_nearby = attended

    @property
    def answered_from_afar(self) -> bool:
        """Whether somebody answers here now without an output of this router."""
        return self._answered_from_afar is not None and self._answered_from_afar()

    def ask_from_afar(self, answered: Callable[[], bool]) -> None:
        """Let ``answered`` say whether somebody takes questions from elsewhere."""
        self._answered_from_afar = answered

    def note_answerer(self, output: Any) -> None:
        """Count ``output`` if it declares ``supports_interactive = True``."""
        if getattr(output, "supports_interactive", None) is True:
            self._attended = True

    def note_answer(self) -> None:
        """Remember that somebody answered."""
        self._attended = True

    async def emit_and_wait(
        self, event: OutputEvent, timeout_s: float | None = None
    ) -> UIReply:
        """Emit an interactive event and await its first reply or timeout marker."""
        return await self.widgets.wait_legacy(event, timeout_s)

    def submit_reply(self, reply: UIReply) -> bool:
        """Deliver a renderer reply and report whether it resolved a pending event."""
        return self.submit_reply_with_status(reply)[0]

    def submit_reply_with_status(self, reply: UIReply) -> tuple[bool, str]:
        """Deliver a reply with accepted, unknown, or superseded status."""
        return self.widgets.submit_legacy_reply(reply)

    def _broadcast_interactive_closed(self, event_id: str) -> None:
        """Synchronously advise renderers once that an interaction is no longer pending."""
        self.widgets.close_legacy(event_id, "superseded")
