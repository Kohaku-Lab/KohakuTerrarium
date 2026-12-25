"""The record of a sub-agent run in the session of its creature."""

import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from kohakuterrarium.modules.subagent.result import SubAgentResult
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.modules.subagent.base import SubAgent

logger = get_logger(__name__)

# Seconds between two writes of a run that goes on.
SAVE_EVERY_S = 15.0
RUNNING = "running"
_CUT_OFF = "KT ended while this sub-agent was at work."
_PREVIEW_CHARS = 500


def as_read(meta: dict[str, Any]) -> dict[str, Any]:
    """The saved ``meta`` of a run that nobody runs now: one still open was cut off."""
    if meta.get("status") != RUNNING:
        return meta
    return {**meta, "status": "cancelled", "success": False, "error": _CUT_OFF}


def _status(result: SubAgentResult | None) -> str:
    if result is None:
        return RUNNING
    if result.stopped:
        return "cancelled"
    return "done" if result.success else "error"


class RunRecord:
    """Writes one run down: at its start, while it goes on and at its end.

    ``place`` gives the session and the name of the creature in it, which may both
    change while the sub-agent runs; the run then goes on where its creature is.
    """

    def __init__(
        self,
        child: "SubAgent",
        job_id: str,
        place: Callable[[], tuple[Any, str]],
        run: int | None = None,
    ) -> None:
        self._child = child
        self._job_id = job_id
        self._place = place
        self._saved_in: tuple[Any, str] | None = None
        self._saved_at = 0.0
        self.run = run

    def save(self, result: SubAgentResult | None = None) -> None:
        """Write the run down as it is now; a run that goes on not too often."""
        soon = time.monotonic() - self._saved_at < SAVE_EVERY_S
        if result is None and self._saved_in is not None and soon:
            return
        place = store, parent = self._place()
        if store is None:
            return
        name = self._child.config.name
        try:
            if place != self._saved_in:
                self.run = self._number(store, parent, name)
            store.save_subagent(
                parent=parent,
                name=name,
                run=self.run,
                meta=self.meta(result),
                conv_json=self._child.conversation.to_json(),
            )
        except Exception as e:
            logger.warning(
                "Sub-agent run not saved", subagent=name, error=str(e), exc_info=True
            )
            return
        self._saved_in, self._saved_at = place, time.monotonic()

    def _number(self, store: Any, parent: str, name: str) -> int:
        """The number of the run in ``store``, which may have taken it over."""
        if self._saved_in is None and self.run is not None:
            return self.run
        if self._saved_in is not None:
            row = store.find_subagent_run(self._job_id, parent=parent)
            if row is not None:
                return row["run"]
        return store.free_subagent_run(parent, name).run

    def meta(self, result: SubAgentResult | None = None) -> dict[str, Any]:
        """What is known of the run; ``result`` once it is over."""
        child, so_far = self._child, result or self._child.build_result()
        source = child.snapshot.provenance if child.snapshot else None
        meta = {
            "job_id": self._job_id,
            "name": child.config.name,
            "run": self.run,
            "task": child.task_text,
            "audience": child.audience,
            "inherited_message_count": child.inherited_message_count,
            "source": source,
            **so_far.facts(),
            **child.runs_on(),
            "status": _status(result),
            "success": result.success if result else None,
            "error": result.error if result else None,
            "interrupted": so_far.interrupted,
            "cancelled": so_far.cancelled,
            "limit_reached": so_far.metadata.get("limit_reached"),
            "stop_parts": so_far.metadata.get("stop_parts"),
            "output_preview": so_far.output[:_PREVIEW_CHARS],
        }
        if (side := child.side) is None:
            return meta
        # The title is refined in the saved record meanwhile.
        saved = self._saved_meta()
        return side.total(meta) | {
            "title": saved.get("title") or side.title,
            "title_source": saved.get("title_source", "heuristic"),
            "title_at_turn": saved.get("title_at_turn", 0),
            "side_turn": side.turn,
        }

    def _saved_meta(self) -> dict[str, Any]:
        store, parent = self._place()
        if store is None or self.run is None:
            return {}
        return store.load_subagent_meta(parent, self._child.config.name, self.run) or {}


__all__ = ["RUNNING", "RunRecord", "as_read"]
