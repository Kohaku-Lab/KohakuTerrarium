"""Which questions to the user are open, kept where lists of sessions read it."""

from collections.abc import Mapping
from datetime import datetime
from typing import Any

OPEN_QUESTIONS = "open_questions"


class QuestionRecordsMixin:
    """The open questions of each creature, as short rows in the metadata."""

    def note_open_questions(self, agent: str, rows: list[dict[str, Any]]) -> None:
        """Keep ``rows`` as all that ``agent`` asks the user now."""
        kept = self.open_questions_noted()
        if kept.get(agent, []) == rows:
            return
        kept.pop(agent, None)
        if rows:
            kept[agent] = rows
        self.meta[OPEN_QUESTIONS] = kept
        self.tell_choice()

    def last_question_row(self, agent: str, prefix: str) -> dict[str, Any] | None:
        """The newest question of ``agent`` whose id starts with ``prefix``."""
        return next(
            (
                event
                for event in self.iter_events_reversed(agent)
                if event.get("type") == "widget"
                and str(event.get("widget_id") or "").startswith(prefix)
            ),
            None,
        )

    def forked_at(self) -> float:
        """When this session became one of its own, by a fork; 0 for any other."""
        lineage = self.meta.get("lineage") or {}
        made = (lineage.get("fork") or {}).get("fork_created_at")
        return datetime.fromisoformat(made).timestamp() if made else 0.0

    def open_questions_noted(self) -> dict[str, list[dict[str, Any]]]:
        """Per creature, its open questions as last noted."""
        kept = self.meta.get(OPEN_QUESTIONS)
        return dict(kept) if isinstance(kept, dict) else {}


def open_questions_in(meta: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Every open question of the session's creatures, each with its ``creature``."""
    kept, there = meta.get(OPEN_QUESTIONS), meta.get("agents")
    return [
        {"creature": creature, **row}
        for creature, rows in (kept.items() if isinstance(kept, dict) else ())
        if not there or creature in there
        for row in rows
    ]


__all__ = ["OPEN_QUESTIONS", "QuestionRecordsMixin", "open_questions_in"]
