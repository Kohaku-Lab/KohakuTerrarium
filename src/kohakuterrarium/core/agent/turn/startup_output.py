"""Tell output of the startup trigger apart from output of the user's turns.

``_turn_index`` / ``_branch_id`` say where the agent stands in its history.
Output sinks ask :func:`output_turn` which turn an event is filed under, which
is none at all for startup work.
"""

from typing import Any

from kohakuterrarium.core.event_inbox import EventEnvelope
from kohakuterrarium.core.events import EventType

_COMPLETION_TYPES = ("tool_complete", "subagent_output")


class StartupOutput:
    """Track the running turn and the jobs a startup turn has left open.

    Startup work is the startup trigger's turn plus the turns that only deliver
    results of its jobs. It is over once a turn with any other input begins.
    """

    def __init__(self) -> None:
        self._run: list[EventEnvelope] | None = None
        self._jobs: set[str] = set()

    @property
    def running(self) -> bool:
        """Whether the current turn is startup work, by everything it has claimed."""
        if not self._run:
            return False
        if self._run[0].event.type == EventType.STARTUP:
            return True
        return all(
            env.event.type in _COMPLETION_TYPES and env.event.job_id in self._jobs
            for env in self._run
        )

    def begin_turn(self, run: list[EventEnvelope]) -> None:
        """Follow ``run``, the live list that mid-turn arrivals are added to."""
        self._run = run
        self._forget_jobs_unless_running()

    def end_turn(self) -> None:
        self._forget_jobs_unless_running()
        self._run = None

    def job_started(self, job_id: str) -> None:
        if self.running:
            self._jobs.add(job_id)

    def owns(self, job_id: str, other_jobs: Any = ()) -> bool:
        """Whether an event is startup output.

        ``other_jobs`` are the tracked jobs; one that startup work did not start
        keeps reporting to the user turn it came from.
        """
        if job_id and job_id in self._jobs:
            return True
        return self.running and not (job_id and job_id in other_jobs)

    def _forget_jobs_unless_running(self) -> None:
        if not self.running:
            self._jobs.clear()


def startup_work_running(agent: Any) -> bool:
    """Whether ``agent`` is in a turn that is startup work."""
    startup = getattr(agent, "_startup_output", None)
    return isinstance(startup, StartupOutput) and startup.running


def output_turn(agent: Any, kind: str = "", job_id: str = "") -> tuple[Any, Any, Any]:
    """Return the turn, branch and parent path that ``agent``'s output is filed under.

    ``(0, 0, [])`` stands for no turn, as before the first user message. ``kind``
    names the event: one that rewrites history stays at the agent's position.
    """
    startup = getattr(agent, "_startup_output", None)
    if (
        isinstance(startup, StartupOutput)
        and not _rewrites_history(kind)
        and startup.owns(job_id, getattr(agent, "_job_spawn_turn", None) or ())
    ):
        return 0, 0, []
    return (
        getattr(agent, "_turn_index", None),
        getattr(agent, "_branch_id", None),
        getattr(agent, "_parent_branch_path", None),
    )


def _rewrites_history(kind: str) -> bool:
    kind = kind.removeprefix("activity:")
    return kind.startswith("compact_") or kind == "context_cleared"
