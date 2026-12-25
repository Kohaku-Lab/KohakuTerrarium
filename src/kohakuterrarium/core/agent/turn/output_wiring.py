"""Turn-end output-wiring emission for the Agent.

Emit configured agent output wiring after a turn completes.

Emission is deferred while the turn owes a deliverable background result, but not for
a command that runs on: a server never ends.
Membership in ``_turn_dispatched_bg``, rather than current job status, closes a
race where a completed job's queued follow-up still owns the emission.
"""

from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.core.incoming.startup_output import output_turn
from kohakuterrarium.core.output_wiring import CIRCLE_ROUNDS
from kohakuterrarium.modules.tool.base import BaseTool
from kohakuterrarium.session.history.inbound import RESTARTED
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass(slots=True)
class TurnEnding:
    """How a turn ended.

    ``said`` is all its text, ``failure`` why it failed, and ``stopped`` that it was
    cut short, by whomever. Without ``publish_content`` its text is not handed on.
    """

    said: str = ""
    publish_content: bool = True
    failure: str = ""
    stopped: bool = False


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

    def _unfinished_note(self, trigger_event: TriggerEvent, ending: TurnEnding) -> str:
        """What a receiver is told about a turn that was cut short, else nothing."""
        context = trigger_event.context or {}
        if ending.failure:
            why = f"It failed: {ending.failure}"
        elif reason := context.get("turn_stopped"):
            why = f"It was stopped: {reason}."
        elif ending.stopped:
            why = "It was interrupted."
        else:
            return ""
        return f"[Note: the sender did not finish this turn. {why}]"

    def _says_nothing_new(self, content: str) -> bool:
        """Whether a turn ends without words, or with those before and no work done."""
        if not content:
            return True
        same = content == getattr(self, "_wired_text", None)
        return same and not getattr(self, "_turn_worked", False)

    async def hand_on(self, said: str) -> None:
        """Give the receivers the last words of a turn that a restart cut off after them."""
        self._last_turn_text = [said]
        await self._emit_output_wiring(TriggerEvent(RESTARTED), TurnEnding(said))

    async def _emit_output_wiring(
        self, trigger_event: TriggerEvent, ending: TurnEnding
    ) -> None:
        """Emit a ``creature_output`` event for each configured wiring entry.

        Called at the end of ``_finalize_processing``. No-op when no resolver is
        attached (standalone mode). Skips while this turn still owes the result of a
        sub-agent or a background tool; its completion drives a follow-up turn
        whose finalization re-emits with the real result.

        Wired or not, the creator of the creature hears of a turn it would not learn
        of, unless the user asked for it or ended it.

        A failure goes to the receivers as a note. The event names the creatures
        that failed on the way to it; one that is among them and fails again tells
        nobody, so creatures wired in a circle do not keep waking each other. It counts
        too how often each creature passed something on: one that was told of the circle
        and has nothing new to say ends it.
        """
        entries = getattr(self.config, "output_wiring", None) or []
        me = getattr(self, "_creature_id", self.config.name)
        context = trigger_event.context or {}
        failed = list(context.get("failed") or ())
        passed = dict(
            context.get("passed") or getattr(self, "_wire_passed", None) or {}
        )
        resolver = getattr(self, "_wiring_resolver", None)
        if resolver is None:
            return
        if ending.failure and me in failed:
            return
        failed = [one for one in failed if one != me] + [me] * bool(ending.failure)
        if getattr(self, "_turn_held", False):
            # It goes on with this turn later.
            self._wire_passed = passed
            return
        if self._has_unfinished_turn_bg_jobs():
            logger.debug(
                "Output wiring deferred — this turn still owes a "
                "deliverable background completion",
                source=self.config.name,
            )
            self._wire_passed = passed
            return

        self._wire_passed = {}
        content = (
            "".join(self._last_turn_text).strip() if ending.publish_content else ""
        )
        told = max(passed.values(), default=0) >= CIRCLE_ROUNDS and not ending.failure
        ends = told and self._says_nothing_new(content)
        self._wired_text = content
        if passed or trigger_event.type == EventType.CREATURE_OUTPUT:
            # A wire to another machine may name it either way.
            for name in {me, self.config.name}:
                passed[name] = passed.get(name, 0) + 1
        turn_index, _, _ = output_turn(self)
        turn = {
            "source": me,
            "content": content,
            "source_event_type": trigger_event.type,
            "turn_index": turn_index,
            **({"failed": failed} if failed else {}),
        }
        note = self._unfinished_note(trigger_event, ending)
        cut = ending.failure or context.get("turn_stopped")
        by_hand = trigger_event.type == EventType.USER_INPUT or (
            ending.stopped and not cut
        )
        try:
            if entries:
                await resolver.emit(
                    **turn,
                    entries=entries,
                    note=note,
                    **({"passed": passed} if passed else {}),
                    **({"ends": True} if ends else {}),
                )
            if not by_hand:
                worked = getattr(self, "_turn_worked", False)
                await resolver.tell_creator(**turn, problem=note, worked=worked)
        except Exception as exc:
            logger.warning(
                "Output wiring resolver raised - dropping emission",
                source=self.config.name,
                error=str(exc),
                exc_info=True,
            )

    async def _tell_rest(self, *_turn: Any) -> None:
        """Let those go on who wait for a word that this creature might still say."""
        self.turn_over = True
        self.reads_later.look()
        resolver = getattr(self, "_wiring_resolver", None)
        if resolver is None:
            return
        try:
            await resolver.rests()
        except Exception as exc:
            logger.warning(
                "The creators of waiting creatures were not told",
                source=self.config.name,
                error=str(exc),
                exc_info=True,
            )
