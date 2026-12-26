"""Read-only observation of a creature's processing lifecycle."""

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.utils.deferred import deferred

refusal_from = deferred("kohakuterrarium.utils.refusal:Refusal.of")

# Its ``outage`` tells which service a creature waits for, None when it does not.
OUTAGE_ACTIVITY = "service_outage"
# Its ``silence`` lists the requests that a service has not begun to answer.
SILENCE_ACTIVITY = "service_silence"
# Its ``outputs`` lists what a creature passed on by wire and another machine has not got.
OUTPUT_WAITS_ACTIVITY = "output_waits"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def fails_turn(activity_type: str, metadata: dict) -> bool:
    """Whether an activity means that the turn it came up in went wrong."""
    return (
        activity_type in ("processing_error", "turn_error")
        and not metadata.get("stopped")
        and metadata.get("error_type") != "CompactError"
    )


def is_of_service(metadata: dict) -> bool:
    """Whether the service of the model gave the error of a turn, by failing or refusing."""
    refusal = refusal_from(metadata.get("refusal") or {})
    return bool(metadata.get("passing") or refusal and not refusal.again)


def _seconds_between(start: str, end: str) -> float:
    passed = datetime.fromisoformat(end) - datetime.fromisoformat(start)
    return max(0.0, passed.total_seconds())


class TurnObserver(BaseOutputModule):
    """Track existing processing markers without emitting output.

    ``outcome`` says how the last turn ended: ``completed``, ``interrupted``,
    ``stopped`` (a plugin ended it) or ``failed``. An error outranks a stop,
    and a stop outranks an interrupt. ``on_change`` is called when a turn begins or
    ends and when a question may have been asked or answered.
    """

    started_at: str | None = None
    ended_at: str | None = None
    outcome: str = "completed"
    # How many turns have begun; two of them may carry the same times.
    number: int = 0
    # The last turn ended because the model's service failed or refused.
    service_failed: bool = False
    # Seconds of the turn in which a model's service was waited for, and since when.
    waited_s: float = 0.0
    waits_since: str | None = None
    # What a failed or stopped turn said about it.
    why: str = ""

    def __init__(self, on_change: Callable[[], None] | None = None) -> None:
        super().__init__()
        self._on_change = on_change

    @property
    def in_turn(self) -> bool:
        return self.started_at is not None and self.ended_at is None

    def _tell(self) -> None:
        if self._on_change is not None:
            self._on_change()

    def recall_failure(
        self, started_at: float, ended_at: float, service_failed: bool
    ) -> None:
        """Take the failed last turn of an earlier run for the last one, until another begins."""
        if self.started_at is not None:
            return
        self.started_at, self.ended_at = (
            datetime.fromtimestamp(at, timezone.utc).isoformat()
            for at in (started_at, ended_at)
        )
        self.outcome = "failed"
        self.service_failed = service_failed

    async def write(self, content: str) -> None:
        pass

    async def on_processing_start(self) -> None:
        self.number += 1
        self.started_at = utc_now()
        self.ended_at = None
        self.outcome = "completed"
        self.service_failed = False
        self.waited_s = 0.0
        if self.waits_since is not None:
            self.waits_since = self.started_at
        self.why = ""
        self._tell()

    async def on_processing_end(self) -> None:
        if self.in_turn:
            self.ended_at = utc_now()
            if self.waits_since is not None:
                # A sub-agent in the background waits on after the turn.
                self.waited_s += _seconds_between(self.waits_since, self.ended_at)
                self.waits_since = self.ended_at
            self._tell()

    async def on_widget(self, event: OutputEvent) -> None:
        self._tell()

    def on_widget_close(self, event: OutputEvent) -> None:
        self._tell()

    def on_activity(self, activity_type: str, detail: str) -> None:
        self.on_activity_with_metadata(activity_type, detail, {})

    def on_activity_with_metadata(
        self, activity_type: str, detail: str, metadata: dict
    ) -> None:
        if activity_type == OUTAGE_ACTIVITY:
            self._note_wait(metadata["outage"] is not None)
            self._tell()
        if not self.in_turn:
            return
        if fails_turn(activity_type, metadata):
            self.outcome = "failed"
            refusal = refusal_from(metadata.get("refusal") or {})
            self.service_failed = is_of_service(metadata)
            self.why = (
                refusal.plain() if refusal else str(metadata.get("error") or detail)
            )
        elif activity_type in ("processing_error", "turn_error"):
            if metadata.get("stopped") and self.outcome != "failed":
                self.outcome = "stopped"
                self.why = str(metadata.get("error") or detail)
        elif activity_type == "interrupt" and self.outcome == "completed":
            self.outcome = "interrupted"

    def _note_wait(self, waits: bool) -> None:
        if waits == (self.waits_since is not None):
            return
        now = utc_now()
        if waits:
            self.waits_since = now
            return
        self.waited_s += _seconds_between(self.waits_since, self.ended_at or now)
        self.waits_since = None

    def read(self, agent: Any, *, input_failed_at: str | None = None) -> dict[str, Any]:
        """The turn's ``number``, state and times, the ``job`` it runs now, by name, the
        ``ask`` it waits with (``WidgetService.pending_question``), all its open
        ``questions`` of the tool ``ask``, the model's service it waits for
        (``OutageDesk.told``), since when, how long it waited before, and when a person
        last asked it for something (``asked_at``).
        """
        started_at, ended_at = self.started_at, self.ended_at
        job_name = ask = None
        if input_failed_at is not None:
            state, ended_at = "failed", input_failed_at
            if self.ended_at is not None:
                started_at = None
        elif agent.output_router.widgets.has_pending_reply():
            state, ended_at = "waiting", None
            ask = agent.output_router.widgets.pending_question()
        elif started_at is None:
            state = "idle"
        else:
            jobs = agent.executor.job_store.get_all_statuses()
            open_jobs = [job for job in jobs if not job.is_complete]
            if ended_at is None or open_jobs or _has_queued_results(agent):
                state, ended_at = "running", None
                if open_jobs:
                    job_name = max(open_jobs, key=lambda job: job.start_time).type_name
            else:
                state = self.outcome
                ended_at = max(
                    [
                        ended_at,
                        *(
                            job.end_time.astimezone(timezone.utc).isoformat()
                            for job in jobs
                            if job.end_time
                        ),
                    ]
                )
        return {
            "number": self.number,
            "state": state,
            "started_at": started_at,
            "ended_at": ended_at,
            "job": job_name,
            "ask": ask,
            "questions": agent.output_router.widgets.questions.listed,
            "outage": agent.outage.told() if state == "running" else None,
            "waits_since": self.waits_since if state == "running" else None,
            "waited_s": round(self.waited_s, 1),
            "asked_at": getattr(agent, "person_asked_at", None),
        }


def _has_queued_results(agent: Any) -> bool:
    return agent._event_inbox.has_event(lambda event: event.type == "tool_complete")
