"""Derive a per-creature status snapshot from a ``Creature`` runtime.

State priorities (highest first, used by the roster at narrow widths):

    waiting > working > stopped > idle

- ``waiting``: the ``ask`` tool or the ``permgate`` plugin asks the user.
- ``working``: a turn of the controller runs.
- ``stopped``: the creature does not run.
- ``idle``: none of these.
"""

from dataclasses import dataclass
from typing import Any, Literal

from kohakuterrarium.builtins.ktui.words import say

StatusState = Literal["working", "idle", "waiting", "stopped"]


@dataclass(frozen=True)
class CreatureStatus:
    """Pure snapshot of one creature's state for the roster."""

    creature_id: str
    name: str
    state: StatusState
    activity: str
    # Answers not seen yet; counted only for unfocused creatures.
    unread: int = 0
    # Canonical profile name is empty when the model cannot be resolved.
    model: str = ""


# Lower values survive first when narrow layouts hide roster slots.
STATE_PRIORITY: dict[StatusState, int] = {
    "waiting": 0,
    "working": 1,
    "stopped": 2,
    "idle": 3,
}


_ACTIVITY_MAX = 40


def _truncate(text: str, limit: int = _ACTIVITY_MAX) -> str:
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)] + "…"


def _model_identifier(agent: Any) -> str:
    """Return the canonical LLM identifier with a raw-model fallback."""
    if agent is None:
        return ""
    ident = getattr(agent, "llm_identifier", None)
    if callable(ident):
        try:
            value = ident()
        except Exception:
            value = ""
        if value:
            return value
    return getattr(getattr(agent, "llm", None), "model", "") or ""


def _is_processing(agent: Any) -> bool:
    """``True`` if the controller turn is in flight."""
    task = getattr(agent, "_processing_task", None)
    return task is not None and not task.done()


def _pending_question(agent: Any) -> dict[str, Any] | None:
    """The oldest question of the creature that waits for the user."""
    router = getattr(agent, "output_router", None)
    return router.widgets.pending_question() if router is not None else None


def _running_job_summary(agent: Any) -> str:
    """The name of the tool or sub-agent that started last and still runs."""
    executor = getattr(agent, "executor", None)
    jobs = executor.get_running_jobs() if executor is not None else []
    return _truncate(jobs[-1].type_name) if jobs else ""


def _question_summary(question: dict[str, Any]) -> str:
    """The tool that asks to run, or the question itself, in short."""
    asks = f"{question['tool']}: {question['text']}" if question["tool"] else ""
    text = asks or question["text"]
    return _truncate(text) if text else say("a question for you")


def derive_status(creature: Any) -> CreatureStatus:
    """Derive a read-only roster snapshot from current creature state."""
    cid = getattr(creature, "creature_id", "") or ""
    agent = getattr(creature, "agent", None)
    state: StatusState = "idle"
    activity = say("idle")
    if not getattr(creature, "is_running", False):
        state, activity = "stopped", say("stopped")
    elif (question := _pending_question(agent)) is not None:
        state, activity = "waiting", _question_summary(question)
    elif _is_processing(agent):
        state = "working"
        activity = _running_job_summary(agent) or say("generating")
    return CreatureStatus(
        creature_id=cid,
        name=getattr(creature, "name", "") or cid or "creature",
        state=state,
        activity=activity,
        model=_model_identifier(agent),
    )


__all__ = ["CreatureStatus", "StatusState", "STATE_PRIORITY", "derive_status"]
