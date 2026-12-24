"""Turn-end output-wiring emission for the Agent.

Emit configured agent output wiring after a turn completes.

Emission is deferred while the turn owes a deliverable background result, but not for
a command that runs on: a server never ends.
Membership in ``_turn_dispatched_bg``, rather than current job status, closes a
race where a completed job's queued follow-up still owns the emission.
"""

from kohakuterrarium.core.agent.turn.startup_output import output_turn
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.modules.tool.base import BaseTool
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class AgentOutputWiringMixin:
    """Emit output wiring while guarding deferred background results."""

    def _has_unfinished_turn_bg_jobs(self) -> bool:
        """Return whether this turn still owes a deferred output emission.

        Set membership remains authoritative after a job stops running because
        its queued completion may still own the follow-up emission. Mid-turn
        folding removes jobs whose results were consumed by the current turn.
        """
        owed = getattr(self, "_turn_dispatched_bg", None) or ()
        return any(not self._is_running_command(job_id) for job_id in owed)

    def _is_running_command(self, job_id: str) -> bool:
        """Whether this job is a command that has not reported back yet."""
        kind, name, _ = self._open_calls.get(job_id, ("", "", {}))
        tool = self.executor.get_tool(name) if kind == "tool" else None
        return isinstance(tool, BaseTool) and tool.moves_to_background

    def _unfinished_note(self, trigger_event: TriggerEvent, failure: str) -> str:
        """What a receiver is told about a turn that was cut short, else nothing."""
        context = trigger_event.context or {}
        if failure:
            why = f"It failed: {failure}"
        elif reason := context.get("turn_stopped"):
            why = f"It was stopped: {reason}."
        elif self._interrupt_requested or context.get("interrupted_by_user"):
            why = "It was interrupted."
        else:
            return ""
        return f"[Note: the sender did not finish this turn. {why}]"

    async def _emit_output_wiring(
        self,
        trigger_event: TriggerEvent,
        *,
        publish_content: bool = True,
        failure: str = "",
    ) -> None:
        """Emit a ``creature_output`` event for each configured wiring entry.

        Called at the end of ``_finalize_processing``. No-op when the
        creature has no wiring configured or no resolver is attached
        (standalone mode). Skips while this turn still owes the result of a
        sub-agent or a background tool; its completion drives a follow-up turn
        whose finalization re-emits with the real result.

        A ``failure`` goes to the receivers as a note. The event names the creatures
        that failed on the way to it; one that is among them and fails again tells
        nobody, so creatures wired in a circle do not keep waking each other.
        """
        entries = getattr(self.config, "output_wiring", None) or []
        me = getattr(self, "_creature_id", self.config.name)
        failed = list((trigger_event.context or {}).get("failed") or ())
        if failure and me in failed:
            return
        failed = [one for one in failed if one != me] + [me] * bool(failure)
        resolver = getattr(self, "_wiring_resolver", None)
        if not entries or resolver is None:
            return

        if self._has_unfinished_turn_bg_jobs():
            logger.debug(
                "Output wiring deferred — this turn still owes a "
                "deliverable background completion",
                source=self.config.name,
            )
            return

        content = "".join(self._last_turn_text).strip() if publish_content else ""
        turn_index, _, _ = output_turn(self)
        try:
            await resolver.emit(
                source=me,
                content=content,
                source_event_type=trigger_event.type,
                turn_index=turn_index,
                entries=entries,
                note=self._unfinished_note(trigger_event, failure),
                **({"failed": failed} if failed else {}),
            )
        except Exception as exc:
            logger.warning(
                "Output wiring resolver raised - dropping emission",
                source=self.config.name,
                error=str(exc),
                exc_info=True,
            )
