"""Reports finished calls to the plugins and ends a turn one of them stops."""

from typing import Any

from kohakuterrarium.core.controller.controller import Controller
from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.modules.plugin.calls import CallEnd, StopTurn

_OWN_WORK = frozenset({EventType.TOOL_COMPLETE, EventType.SUBAGENT_OUTPUT})


class AgentCallEndsMixin:
    """Follow the model's calls from dispatch to their result.

    ``_open_calls`` holds the running ones by job id and ``_ended_calls`` those
    the plugins have not heard about yet.
    """

    def _init_call_ends_state(self) -> None:
        self._open_calls: dict[str, tuple[str, str, dict[str, Any]]] = {}
        self._ended_calls: list[CallEnd] = []
        self._outside_input = False
        self._turn_stopped = ""

    def _open_call(self, job_id: str, kind: str, name: str, args: dict) -> None:
        given = {k: v for k, v in args.items() if not k.startswith("_")}
        self._open_calls[job_id] = (kind, name, given)

    def _end_call(self, job_id: str, result: Any) -> None:
        """Note the result of a job; a cancelled one says nothing about the call."""
        call = self._open_calls.pop(job_id, None)
        if call is None:
            return
        if isinstance(result, TriggerEvent):
            facts = result.context or {}
            metadata = facts.get("result_metadata")
            error = facts.get("error") or ""
            success = not error and facts.get("exit_code") in (None, 0)
            cancelled = facts.get("cancelled") or facts.get("interrupted")
        elif isinstance(result, BaseException):
            metadata, error, success = None, str(result), False
            cancelled = not isinstance(result, Exception)
        else:
            metadata = getattr(result, "metadata", None)
            error = getattr(result, "error", None) or ""
            success = bool(getattr(result, "success", not error))
            cancelled = getattr(result, "cancelled", False) or getattr(
                result, "interrupted", False
            )
        if cancelled:
            return
        kind, name, args = call
        refused = isinstance(metadata, dict) and metadata.get("refused")
        self._ended_calls.append(
            CallEnd(kind, name, args, not refused, success, str(error))
        )

    def _note_turn_events(self, events: list[TriggerEvent]) -> None:
        """Remember that something from outside waits for the model's answer."""
        if any(event.type not in _OWN_WORK for event in events):
            self._outside_input = True

    async def _stopped_by_plugin(self, controller: Controller) -> bool:
        """Report the ended calls and end the turn when a plugin asks for it.

        A turn with new input from outside goes on, so the input is answered.
        """
        ended, self._ended_calls = self._ended_calls, []
        stop: StopTurn | None = None
        for call in ended if self.plugins is not None else ():
            stop = await self.plugins.call_ended(call) or stop
        answers, self._outside_input = self._outside_input, False
        if stop is None or answers:
            return False
        await controller.take_pending_events()
        self._turn_stopped = stop.reason
        self.output_router.notify_activity(
            "processing_error",
            f"Stopped: {stop.reason}",
            metadata={
                "error_type": "Stopped",
                "error": stop.reason,
                "stopped": True,
                **({"stop_parts": dict(stop.parts)} if stop.parts else {}),
            },
        )
        return True
