"""Who listens to the text of a turn: programs that asked for it, and chat replies."""

from typing import Any

from kohakuterrarium.core.agent.turn.steps.running import RunningTurn
from kohakuterrarium.core.turn import ReplyCapture


class AgentCapturesMixin:
    """Attach captures to the turns that take the events they came with."""

    output_router: Any
    running_turn: RunningTurn | None

    def _init_captures_state(self) -> None:
        # Live chat reply captures this agent still writes into.
        self._reply_captures: set[ReplyCapture] = set()

    def _track_reply_capture(self, capture: Any) -> None:
        if isinstance(capture, ReplyCapture):
            self._reply_captures.add(capture)

    def _close_reply_capture(self, capture: Any) -> None:
        if isinstance(capture, ReplyCapture):
            capture.close()
            self._reply_captures.discard(capture)

    def _close_all_reply_captures(self) -> None:
        for capture in list(self._reply_captures):
            self._close_reply_capture(capture)

    def _await_turn(self, capture: Any) -> None:
        """Keep ``capture`` until a turn has taken the event it came with."""
        if isinstance(capture, ReplyCapture):
            self._track_reply_capture(capture)
            capture.mark_queued()

    def _hear(self, turn: RunningTurn, capture: Any) -> None:
        """Have ``capture`` hear what ``turn`` says from now on."""
        if capture is None:
            return
        self._track_reply_capture(capture)
        if capture not in turn.captures:
            if isinstance(capture, ReplyCapture):
                capture.attach_turn()
            turn.captures.append(capture)
            self.output_router.add_secondary(capture)

    def _attach_capture(self, turn: RunningTurn, capture: Any) -> None:
        """Have ``capture`` hear ``turn``, which has taken its event."""
        self._hear(turn, capture)
        if isinstance(capture, ReplyCapture):
            capture.mark_queued(False)

    def _detach_captures(self, turn: RunningTurn) -> None:
        for capture in turn.captures:
            self.output_router.remove_secondary(capture)
        for capture in turn.captures:
            if isinstance(capture, ReplyCapture):
                capture.detach_turn()
                if capture.closed:
                    self._reply_captures.discard(capture)
        turn.captures.clear()


__all__ = ["AgentCapturesMixin"]
