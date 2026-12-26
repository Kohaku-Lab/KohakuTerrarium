"""Status and result tracking for background runtime jobs."""

import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.utils.file.atomic import remove_file
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.llm.message import ContentPart

logger = get_logger(__name__)

_RUNNING = "[Still running in background:"
_BY_THEMSELVES = (
    "Each result comes by itself when it ends: do not start one again and do not "
    "take it for failed.]"
)
# The list as sessions of earlier versions have it.
_OLD_LIST = (
    r"## Running Jobs\n.*?do NOT treat them as failed\.\)"
    r"(?:\n\n## Pending Jobs(?:\n- [^\n]*)+)?"
)
_JOB_LIST = re.compile(
    rf"\A(?:{re.escape(_RUNNING)}.*?{re.escape(_BY_THEMSELVES)}|{_OLD_LIST})\s*",
    re.DOTALL,
)


class JobType(Enum):
    """Kinds of executable work tracked by the runtime."""

    TOOL = "tool"
    SUBAGENT = "subagent"
    COMMAND = "command"
    CREATURE = "creature"


class JobState(Enum):
    """Lifecycle states for tracked jobs."""

    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    ERROR = "error"
    CANCELLED = "cancelled"


# What a job waits for that asked the user something, as for an approval.
WAITS_FOR_USER = "user"


@dataclass
class JobStatus:
    """Track lifecycle, output statistics, and context for one job."""

    job_id: str
    job_type: JobType
    type_name: str
    state: JobState = JobState.PENDING
    start_time: datetime = field(default_factory=datetime.now)
    end_time: datetime | None = None
    output_lines: int = 0
    output_bytes: int = 0
    preview: str = ""
    error: str | None = None
    context: dict[str, Any] = field(default_factory=dict)
    # where the job's command writes its output while it runs; a stopped one's stays readable
    # there until ``JobStore`` lets go of the job
    output_file: Path | None = None
    # What its creature calls that file, when the command runs on another computer.
    output_place: str = ""
    # the job before this one that has to be done first, or ``WAITS_FOR_USER``
    waiting_for: str = ""
    # its call was answered without it: nobody gets its result any more
    answered: bool = False

    @property
    def duration(self) -> float:
        """Return elapsed seconds, using the current time while active."""
        end = self.end_time or datetime.now()
        return (end - self.start_time).total_seconds()

    @property
    def is_complete(self) -> bool:
        """Return whether the job reached a terminal state."""
        return self.state in (JobState.DONE, JobState.ERROR, JobState.CANCELLED)

    @property
    def is_running(self) -> bool:
        """Return whether the job is currently running."""
        return self.state == JobState.RUNNING

    def to_dict(self) -> dict[str, Any]:
        """Serialize status with enum values and ISO-8601 timestamps."""
        return {
            "job_id": self.job_id,
            "job_type": self.job_type.value,
            "type_name": self.type_name,
            "state": self.state.value,
            "start_time": self.start_time.isoformat(),
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "duration": self.duration,
            "output_lines": self.output_lines,
            "output_bytes": self.output_bytes,
            "preview": self.preview,
            "error": self.error,
            "waiting_for": self.waiting_for,
        }

    def for_the_model(self) -> str:
        """The job in a list of those under way."""
        after = f"after {self.duration:.0f} s" if self.is_running else "not started"
        waits = f", waits for {self.waiting_for}" if self.waiting_for else ""
        return f"{self.type_name} ({self.job_id}, {after}{waits})"

    def to_context_string(self) -> str:
        """Format job status for inclusion in controller context."""
        status_str = self.state.value
        duration_str = f"{self.duration:.1f}s"

        parts = [
            f"[{self.job_id}]",
            f"type={self.job_type.value}/{self.type_name}",
            f"status={status_str}",
            f"duration={duration_str}",
        ]

        if self.waiting_for:
            parts.append(f"waiting_for={self.waiting_for}")

        if self.output_lines > 0:
            parts.append(f"lines={self.output_lines}")

        if self.output_bytes > 0:
            parts.append(f"bytes={self.output_bytes}")

        if self.preview:
            preview = self.preview[:100]
            if len(self.preview) > 100:
                preview += "..."
            parts.append(f'preview="{preview}"')

        if self.error:
            parts.append(f'error="{self.error[:50]}"')

        return " ".join(parts)

    def __repr__(self) -> str:
        return (
            f"JobStatus(id={self.job_id!r}, type={self.type_name!r}, "
            f"state={self.state.value}, duration={self.duration:.1f}s)"
        )


# The heading of a failed call in its activity text, by final state.
FINAL_STATE_LABELS = {
    "interrupted": "INTERRUPTED: ",
    "cancelled": "CANCELLED: ",
    "not_started": "",
    "error": "ERROR: ",
}


# The error of a job that ends because its agent does.
AGENT_STOPPED = "Agent stopped while this job was still running."
# The error of a job that the user stopped.
USER_STOPPED = "User manually interrupted this job."
# The error of a job that its creature stopped with ``stop_task``.
CREATURE_STOPPED = "The creature stopped this job."


def failed_final_state(
    interrupted: bool, cancelled: bool, metadata: dict[str, Any] | None
) -> str:
    """How a call with an error ended: a key of ``FINAL_STATE_LABELS``."""
    if interrupted:
        return "interrupted"
    if cancelled:
        return "cancelled"
    if metadata and metadata.get("command_started") is False:
        return "not_started"
    return "error"


@dataclass
class JobResult:
    """Store the complete output and completion metadata for a job."""

    job_id: str
    output: "str | list[ContentPart]" = ""
    exit_code: int | None = None
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    cancelled: bool = False

    @property
    def success(self) -> bool:
        """Return whether the job completed without cancellation or error."""
        return (
            not self.cancelled
            and self.error is None
            and (self.exit_code is None or self.exit_code == 0)
        )

    def get_text_output(self) -> str:
        """Render output to safe text for commands/logging."""
        return render_content_text(self.output)


def generate_job_id(prefix: str = "job") -> str:
    """Generate a unique job ID."""
    short_uuid = uuid.uuid4().hex[:8]
    return f"{prefix}_{short_uuid}"


def running_jobs(agent: Any) -> list["JobStatus"]:
    """An agent's running tools and sub-agents, each once.

    Both runners may share one job store and so report the same job.
    """
    found: dict[str, JobStatus] = {}
    for runner in ("executor", "subagent_manager"):
        listing = getattr(getattr(agent, runner, None), "get_running_jobs", None)
        for status in (listing() if callable(listing) else None) or ():
            found.setdefault(status.job_id, status)
    return list(found.values())


def in_background(agent: Any, job_id: str) -> bool:
    """Whether a running job of ``agent`` goes on without its turn waiting for it."""
    call = getattr(agent, "model_calls", {}).get(job_id)
    return call is None or call.background


def still_running(jobs: "list[JobStatus]") -> str:
    """What the model is told of jobs under way; "" without any."""
    if not jobs:
        return ""
    names = ", ".join(job.for_the_model() for job in jobs)
    return f"{_RUNNING} {names}. {_BY_THEMSELVES}"


def not_named(jobs: "list[JobStatus]", messages: list[Any]) -> "list[JobStatus]":
    """Those of ``jobs`` that nothing behind the newest answer in ``messages`` names."""
    said = []
    for message in reversed(messages):
        if message.role == "assistant":
            break
        said.append(render_content_text(message.content))
    text = "\n".join(said)
    return [job for job in jobs if job.job_id not in text]


def without_job_list(text: str) -> str:
    """A prompt without the list of running jobs that the turn put before it."""
    return _JOB_LIST.sub("", text)


def _discard_output(job: JobStatus) -> None:
    """Deletes what a stopped command had written. A finished command's file is gone already,
    or named in its result because the result was cut."""
    if job.state is JobState.CANCELLED:
        _delete_output(job)


def _delete_output(job: JobStatus) -> None:
    if job.output_file is None:
        return
    try:
        remove_file(job.output_file)
        job.output_file = None
    except OSError as e:
        logger.warning(
            "Output of a command not deleted",
            file_path=str(job.output_file),
            error=str(e),
        )


class JobStore:
    """Retain active jobs and a bounded history of completed results."""

    def __init__(self, max_completed: int = 100):
        """Initialize the store with a completed-job retention limit."""
        self._statuses: dict[str, JobStatus] = {}
        self._results: dict[str, JobResult] = {}
        self._max_completed = max_completed

    def register(self, status: JobStatus) -> None:
        """Register a new job."""
        self._statuses[status.job_id] = status

    def get_status(self, job_id: str) -> JobStatus | None:
        """Get job status by ID."""
        return self._statuses.get(job_id)

    def update_status(
        self,
        job_id: str,
        state: JobState | None = None,
        output_lines: int | None = None,
        output_bytes: int | None = None,
        preview: str | None = None,
        error: str | None = None,
    ) -> JobStatus | None:
        """Update job status fields."""
        status = self._statuses.get(job_id)
        if status is None:
            return None

        if state is not None:
            status.state = state
            if state in (JobState.DONE, JobState.ERROR, JobState.CANCELLED):
                status.end_time = datetime.now()

        if output_lines is not None:
            status.output_lines = output_lines
        if output_bytes is not None:
            status.output_bytes = output_bytes
        if preview is not None:
            status.preview = preview
        if error is not None:
            status.error = error

        return status

    def store_result(self, result: JobResult) -> None:
        """Store job result."""
        self._results[result.job_id] = result
        self._cleanup_old_jobs()

    def get_result(self, job_id: str) -> JobResult | None:
        """Get job result by ID."""
        return self._results.get(job_id)

    def get_running_jobs(self) -> list[JobStatus]:
        """Get all currently running jobs."""
        return [s for s in self._statuses.values() if s.is_running]

    def get_pending_jobs(self) -> list[JobStatus]:
        """Get all pending jobs."""
        return [s for s in self._statuses.values() if s.state == JobState.PENDING]

    def get_completed_jobs(self) -> list[JobStatus]:
        """Get all completed jobs."""
        return [s for s in self._statuses.values() if s.is_complete]

    def get_all_statuses(self) -> list[JobStatus]:
        """Get all job statuses."""
        return list(self._statuses.values())

    def _cleanup_old_jobs(self) -> None:
        """Remove old completed jobs if over limit."""
        completed = self.get_completed_jobs()
        if len(completed) > self._max_completed:
            completed.sort(key=lambda j: j.end_time or j.start_time)
            to_remove = completed[: len(completed) - self._max_completed]
            for job in to_remove:
                self._statuses.pop(job.job_id, None)
                self._results.pop(job.job_id, None)
                _discard_output(job)

    def forget(self, job_id: str) -> None:
        """Let go of a job that is over, with its result and its output file."""
        job = self._statuses.get(job_id)
        if job is None or not job.is_complete:
            return
        del self._statuses[job_id]
        self._results.pop(job_id, None)
        _delete_output(job)

    def discard_outputs(self) -> None:
        """Deletes the output files of stopped commands, when their agent ends."""
        for job in self._statuses.values():
            _discard_output(job)

    def under_way(self) -> list[JobStatus]:
        """The jobs whose results are still to come to the model."""
        return [
            job
            for job in [*self.get_running_jobs(), *self.get_pending_jobs()]
            if not job.answered
        ]
