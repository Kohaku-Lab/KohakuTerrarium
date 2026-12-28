"""Which questions to the user are open, and which Drives need the user, kept where
lists of sessions read it."""

import re
from collections.abc import Mapping
from datetime import datetime
from itertools import islice
from typing import Any

from kohakuterrarium.core.config.foreign.parts import granted_part
from kohakuterrarium.session.own.parts import vouch
from kohakuterrarium.session.store.events.tally import event_failed
from kohakuterrarium.session.store.records.allowed import GRANTED
from kohakuterrarium.utils.limits import current_limits

OPEN_QUESTIONS = "open_questions"
STOPPED_DRIVES = "stopped_drives"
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

    def note_granted_calls(self, agent: str, rows: list[dict[str, Any]]) -> None:
        """Keep ``rows`` as all calls of ``agent`` that a yes lets run, at once on disk."""
        with self.at_once():
            if rows:
                limited = current_limits() is not None
                vouch(self, [granted_part(agent, rows)], limited=limited)
            self.state[f"{agent}{GRANTED}"] = rows

    def granted_calls(self, agent: str) -> list[dict[str, Any]]:
        """What :meth:`note_granted_calls` kept."""
        return list(self.state.get(f"{agent}{GRANTED}") or ())

    def note_stopped_drives(self, rows: dict[str, list[dict[str, Any]]]) -> None:
        """Keep ``rows``, by creature, as all Drives that stopped and need the user."""
        if (self.meta.get(STOPPED_DRIVES) or {}) == rows:
            return
        self.meta[STOPPED_DRIVES] = rows
        self.tell_choice()

    def last_question_row(self, agent: str, prefix: str) -> dict[str, Any] | None:
        """The newest question of ``agent`` whose id starts with ``prefix``."""
        return next(
            (
                event
                for event in self.iter_events_reversed(agent, jobs=False)
                if event.get("type") == "widget"
                and str(event.get("widget_id") or "").startswith(prefix)
            ),
            None,
        )

    def runs_worked(self, agent: str, commands: list[str]) -> list[bool | None]:
        """Whether the newest run of each command in ``agent``'s shell worked.

        ``None`` for one that is not among its last ``RUNS_LOOKED_AT`` events, or that
        ran in a chain which does not tell how it ended.
        """
        wanted = {_bare(one): _chains(one) for one in commands}
        ended: dict[str, bool | None] = {}
        worked: dict[str, bool] = {}
        newest = islice(self.iter_events_reversed(agent), RUNS_LOOKED_AT)
        for event in newest:
            call = str(event.get("call_id") or "")
            if event.get("type") == "tool_result":
                worked.setdefault(call, not event_failed(event))
            elif event.get("type") == "tool_call" and call in worked:
                args = event.get("args")
                said = args.get("command") if isinstance(args, dict) else None
                said, chains = _bare(str(said or "")), _chains(str(said or ""))
                for command in wanted.keys() - ended.keys():
                    if command == said:
                        ended[command] = worked[call]
                    elif holds := [_within(wanted[command], one) for one in chains]:
                        if any(holds):
                            ended[command] = (worked[call] and holds[-1]) or None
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


def _chains(said: str) -> list[list[str]]:
    """The commands of a shell call: those joined by ``&&`` stand together.

    The exit code of the call is that of its last chain.
    """
    chains: list[list[str]] = [[]]
    for part in _JOINED.findall(said):
        if part in (";", "\n"):
            chains.append([])
        elif part != "&&" and (command := _bare(part)):
            chains[-1].append(command)
    return [one for one in chains if one]


def _within(wanted: list[list[str]], chain: list[str]) -> bool:
    if len(wanted) != 1:
        return False
    size = len(wanted[0])
    starts = range(len(chain) - size + 1)
    return any(chain[at : at + size] == wanted[0] for at in starts)


def open_questions_in(meta: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Every open question of the session's creatures, each with its ``creature``."""
    return _by_creature(meta, OPEN_QUESTIONS)


def stopped_drives_in(meta: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The Drives of the session that need the user, each with its ``creature``."""
    return _by_creature(meta, STOPPED_DRIVES)


def _by_creature(meta: Mapping[str, Any], key: str) -> list[dict[str, Any]]:
    kept, there = meta.get(key), meta.get("agents")
    return [
        {"creature": creature, **row}
        for creature, rows in (kept.items() if isinstance(kept, dict) else ())
        if not there or creature in there
        for row in rows
    ]


__all__ = [
    "OPEN_QUESTIONS",
    "STOPPED_DRIVES",
    "QuestionRecordsMixin",
    "open_questions_in",
    "stopped_drives_in",
]
