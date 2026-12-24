"""Which questions to the user are open, kept where lists of sessions read it."""

import re
from collections.abc import Mapping
from datetime import datetime
from itertools import islice
from typing import Any

OPEN_QUESTIONS = "open_questions"
# How far back a command that proves something is looked for.
RUNS_LOOKED_AT = 4000
_REMARK = re.compile(r"\s+#\s.*$")
# A command, or what joins it to the next one; quoted text belongs to its command.
_JOINED = re.compile(
    r"""(?:"(?:\\.|[^"\\])*"|'[^']*'|\\.|[^"'\\;&\n]|&(?!&))+|&&|;|\n"""
)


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

    def runs_worked(self, agent: str, commands: list[str]) -> list[bool | None]:
        """Whether the newest run of each command in ``agent``'s shell worked.

        ``None`` for one that is not among its last ``RUNS_LOOKED_AT`` events.
        """
        wanted = {_bare(one) for one in commands}
        ended: dict[str, bool] = {}
        worked: dict[str, bool] = {}
        newest = islice(self.iter_events_reversed(agent), RUNS_LOOKED_AT)
        for event in newest:
            call = str(event.get("call_id") or "")
            if event.get("type") == "tool_result":
                failed = bool(event.get("error") or event.get("exit_code"))
                worked.setdefault(call, not failed)
            elif event.get("type") == "tool_call" and call in worked:
                args = event.get("args")
                said = args.get("command") if isinstance(args, dict) else None
                for command, went in _runs(str(said or ""), worked[call]):
                    if command in wanted:
                        ended.setdefault(command, went)
                if len(ended) == len(wanted):
                    break
        return [ended.get(_bare(one)) for one in commands]

    def forked_at(self) -> float:
        """When this session became one of its own, by a fork; 0 for any other."""
        lineage = self.meta.get("lineage") or {}
        made = (lineage.get("fork") or {}).get("fork_created_at")
        return datetime.fromisoformat(made).timestamp() if made else 0.0

    def open_questions_noted(self) -> dict[str, list[dict[str, Any]]]:
        """Per creature, its open questions as last noted."""
        kept = self.meta.get(OPEN_QUESTIONS)
        return dict(kept) if isinstance(kept, dict) else {}


def _bare(command: str) -> str:
    """A command without a remark behind it and without spare spaces."""
    return " ".join(_REMARK.sub("", command.strip()).split())


def _runs(said: str, worked: bool) -> list[tuple[str, bool]]:
    """How a shell call ended, and each command that its success shows to have worked."""
    joined: list[str] = []
    for part in _JOINED.findall(said) if worked else ():
        if part in (";", "\n"):
            # The exit code says nothing of what stood before.
            joined.clear()
        elif part != "&&":
            joined.append(_bare(part))
    return [(_bare(said), worked), *((one, True) for one in joined)]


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
