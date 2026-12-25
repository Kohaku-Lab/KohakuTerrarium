"""Reports finished calls to the plugins and ends a turn one of them stops."""

from collections.abc import Iterable
from datetime import datetime, timezone
from typing import Any

from kohakuterrarium.core.events import (
    EventType,
    TriggerEvent,
    is_asked_by_person,
)
from kohakuterrarium.core.jobs.ending import Ending
from kohakuterrarium.core.jobs.label import make_job_label
from kohakuterrarium.core.recovery.outage import go_on_event
from kohakuterrarium.core.tools.results import call_end
from kohakuterrarium.modules.plugin.calls import CallEnd, StopTurn
from kohakuterrarium.session.history.inbound import MORE_ALLOWED

# How much of a call's first text argument names its job.
_ASKED_CHARS = 60
_MORE_TEXT = (
    "[Your last turn was ended because a limit was reached. The user lets you go on "
    "beyond it. Pick up where you left off, and answer what was said meanwhile.]"
)
_MORE_SHOWN = "You allowed more. The creature goes on."


class AgentCallEndsMixin:
    """Follow the model's calls from dispatch to their result.

    ``_open_calls`` holds the running ones by job id, ``_awaited_background``
    those of them in the background whose result comes back to the model, and
    ``_ended_calls`` those the plugins have not heard about yet. ``person_asked_at`` is
    when a turn last took in what somebody wrote at a screen of KT.
    """

    person_asked_at: str | None = None

    def _init_call_ends_state(self) -> None:
        self._open_calls: dict[str, tuple[str, str, dict[str, Any]]] = {}
        self._awaited_background: set[str] = set()
        self._ended_calls: list[CallEnd] = []
        self._outside_input = False
        self._turn_stopped = ""

    def _open_call(self, job_id: str, kind: str, name: str, args: dict) -> None:
        given = {k: v for k, v in args.items() if not k.startswith("_")}
        self._open_calls[job_id] = (kind, name, given)
        self._turn_worked = True

    def _forget_call(self, job_id: str) -> tuple[str, str, dict[str, Any]] | None:
        """Take the call out of the running ones and return it."""
        if job_id in self._awaited_background:
            self._awaited_background.discard(job_id)
            self._settle_wake.set()
        return self._open_calls.pop(job_id, None)

    def running_call(self, job_id: str) -> tuple[str, str]:
        """The kind (``tool`` or ``subagent``) and name of a running call; "" for others."""
        kind, name, _args = self._open_calls.get(job_id, ("", "", {}))
        return kind, name

    def _expect_background_report(self, job_id: str) -> None:
        """Note a background job whose result will start or join a turn.

        A job that has already reported is owed to this turn only.
        """
        self._turn_dispatched_bg.add(job_id)
        if job_id in self._open_calls:
            self._awaited_background.add(job_id)

    def describe_jobs(self, job_ids: Iterable[str]) -> list[str]:
        """Each job as its label and the start of what it was asked to do."""
        lines = []
        for job_id in sorted(job_ids):
            _, label = make_job_label(job_id)
            _, _, args = self._open_calls.get(job_id, ("", "", {}))
            texts = (v for v in args.values() if isinstance(v, str) and v.strip())
            asked = " ".join(next(texts, "").split())
            if len(asked) > _ASKED_CHARS:
                asked = asked[:_ASKED_CHARS] + "..."
            lines.append(f"{label} ({asked})" if asked else label)
        return lines

    def _end_call(self, ending: Ending) -> None:
        """Note the end of a call for the plugins."""
        call = self._forget_call(ending.job_id)
        if call is None:
            return
        kind, name, args = call
        if (ended := call_end(kind, name, args, ending)) is not None:
            self._ended_calls.append(ended)

    def _note_turn_events(self, events: list[TriggerEvent]) -> None:
        """Remember that something from outside, or a person, waits for the answer."""
        if any(event.type != EventType.TOOL_COMPLETE for event in events):
            self._outside_input = True
        if any(map(is_asked_by_person, events)):
            self.person_asked_at = datetime.now(timezone.utc).isoformat()

    @property
    def has_open_work(self) -> bool:
        """Whether the last turn was stopped, or something is not answered yet."""
        last = self.controller.conversation.get_last_message()
        answered = last is None or (last.role == "assistant" and not last.tool_calls)
        return bool(self._turn_stopped) or not answered

    def allow_more(self) -> bool:
        """Raise the limit of a plugin that is reached, and go on with what it stopped.

        False when no limit is reached.
        """
        if self.plugins is None or not self.plugins.allow_more():
            return False
        if not self.has_open_work:
            return True
        detail = "the user allows more than the limit"
        self.post_event(
            go_on_event(MORE_ALLOWED, _MORE_TEXT, detail, shown=_MORE_SHOWN)
        )
        return True

    async def _stopped_by_plugin(self) -> bool:
        """Report the ended calls and end the turn when a plugin asks for it.

        A turn with new input from outside goes on, so the input is answered, unless a
        plugin lets no request be made.
        """
        ended, self._ended_calls = self._ended_calls, []
        stop: StopTurn | None = None
        for call in ended if self.plugins is not None else ():
            stop = await self.plugins.call_ended(call) or stop
        answers, self._outside_input = self._outside_input, False
        if answers:
            stop = None
        if self.plugins is not None:
            stop = await self.plugins.before_request() or stop
        if stop is None:
            return False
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
