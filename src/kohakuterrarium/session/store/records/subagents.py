"""Sub-agent run metadata and conversations."""

import threading
import time
import uuid
from collections.abc import Callable, Collection
from contextlib import AbstractContextManager
from typing import Any, NamedTuple

from kohakuterrarium.session.store.events.counters import restore_subagent_counters
from kohakuterrarium.session.store.records.conversation.runs import RunLines
from kohakuterrarium.session.vault.io import key_text, read_values, scan_keys
from kohakuterrarium.utils.deferred import deferred

run_before_rows = deferred(
    "kohakuterrarium.session.conversation.older.runs:run_before_rows"
)

# What the user said to a run and its model has not read, in the metadata of the run.
UNREAD = "unread"
# How many messages at the start of a run are those of its creature.
INHERITED_COUNT = "inherited_message_count"


class RunKey(NamedTuple):
    """What names one run in a session."""

    parent: str
    name: str
    run: int

    @property
    def prefix(self) -> str:
        """What the keys of its rows begin with."""
        return f"{self.parent}:{self.name}:{self.run}"


def line_of(meta: Any) -> str:
    """The name of the rows with what was said in the run that ``meta`` describes.

    It is that of its job, which stays when the run gets another number or parent.
    """
    if not isinstance(meta, dict):
        return ""
    return str(meta.get("line") or meta.get("job_id") or "")


def with_line(meta: dict, line: str) -> dict:
    """``meta`` of a run whose rows have the name ``line``."""
    rest = {key: value for key, value in meta.items() if key != "line"}
    return rest if line_of(rest) == line else {**rest, "line": line}


class SubagentRecordsMixin:
    """Persist sub-agent runs keyed ``<parent>:<name>:<run>``.

    What was said in one is kept row by row like the conversation of a creature.
    """

    # Opened by the handle part.
    subagents: Any
    run_lines: RunLines
    as_one: Callable[[], AbstractContextManager[None]]

    def _init_subagents(self) -> None:
        self._subagent_runs: dict[str, int] = {}
        self._numbering = threading.Lock()
        # Told the key of each run that was saved.
        self._run_subscribers: list[Callable[[RunKey], None]] = []

    def subscribe_runs(self, callback: Callable[[RunKey], None]) -> None:
        """Have ``callback`` told of each run saved from now on, on the saving thread."""
        self._run_subscribers.append(callback)

    def unsubscribe_runs(self, callback: Callable[[RunKey], None]) -> None:
        """Remove a callback; one that is not registered is no error."""
        if callback in self._run_subscribers:
            self._run_subscribers.remove(callback)

    def _restore_subagent_counters(self) -> None:
        restore_subagent_counters(self.subagents, self._subagent_runs)

    def next_subagent_run(self, parent: str, name: str) -> int:
        """Get the next run index for a sub-agent."""
        sa_key = f"{parent}:{name}"
        with self._numbering:
            run = self._subagent_runs.get(sa_key, 0)
            self._subagent_runs[sa_key] = run + 1
        return run

    def free_subagent_run(self, parent: str, name: str) -> RunKey:
        """A number that no run has, also none that another machine sent."""
        while True:
            key = RunKey(parent, name, self.next_subagent_run(parent, name))
            if self.load_subagent_meta(*key) is None:
                return key

    def reserve_subagent_runs(
        self, other: "SubagentRecordsMixin", parent: Callable[[str], str]
    ) -> None:
        """Number later runs above every run ``other`` has handed out.

        ``parent`` gives the name a parent of ``other`` has here.
        """
        for other_key, run in dict(other._subagent_runs).items():
            owner, _, name = other_key.rpartition(":")
            sa_key = f"{parent(owner)}:{name}"
            self._subagent_runs[sa_key] = max(self._subagent_runs.get(sa_key, 0), run)

    def save_subagent(
        self,
        parent: str,
        name: str,
        run: int,
        meta: dict,
        messages: list[dict] | None = None,
        *,
        of: str = "",
    ) -> None:
        """Save what is known of a run and, if given, everything that was said in it.

        ``of`` is the creature whose conversation it may begin with.
        """
        key = RunKey(parent, name, run)
        if "ts" not in meta:
            meta["ts"] = time.time()
        if messages is not None and not line_of(meta):
            known = line_of(self.load_subagent_meta(*key))
            meta["line"] = known or f"{name}_{uuid.uuid4().hex}"
        with self.as_one():
            if messages is not None:
                self.run_lines.follow(line_of(meta), messages, of)
            self.keep_subagent(key, meta)
        for told in tuple(self._run_subscribers):
            told(key)

    def keep_subagent(self, key: RunKey, meta: dict) -> None:
        """Save what another file or machine knows of a run, and tell nobody."""
        self.subagents[f"{key.prefix}:meta"] = meta

    def subagent_metas(self, keys: Collection[RunKey]) -> dict[RunKey, dict]:
        """The metadata of those of ``keys`` that are saved here."""
        rows = {f"{key.prefix}:meta": key for key in keys}
        found = read_values(self.subagents, list(rows), what="sub-agent run")
        return {rows[key_text(row)]: meta for row, meta in found}

    def subagent_keys(self) -> list[RunKey]:
        """Every run saved here, in key order."""
        found = []
        for key in map(key_text, scan_keys(self.subagents)):
            parts = key.removesuffix(":meta").rsplit(":", 2)
            if key.endswith(":meta") and len(parts) == 3 and parts[2].isdecimal():
                found.append(RunKey(parts[0], parts[1], int(parts[2])))
        return found

    def load_subagent_meta(self, parent: str, name: str, run: int) -> dict | None:
        """Load sub-agent run metadata."""
        try:
            return self.subagents[f"{parent}:{name}:{run}:meta"]
        except KeyError:
            return None

    def load_subagent_run(
        self, parent: str, name: str, run: int
    ) -> tuple[dict | None, list[dict[str, Any]] | None]:
        """What is known of a run, and what was said in it, with what its model has not
        read behind it; None for what is not here.

        How many messages it has from its creature is said as they are here.
        """
        meta = self.load_subagent_meta(parent, name, run)
        line = self.run_lines.newest(line_of(meta)) if line_of(meta) else None
        if line is None:
            said = run_before_rows(self, RunKey(parent, name, run))
        else:
            said = line.messages
        if not isinstance(meta, dict):
            return meta, said
        if line is not None and line.lost:
            shared = meta.get(INHERITED_COUNT) or 0
            meta = {**meta, INHERITED_COUNT: max(0, shared - line.lost)}
        if unread := meta.get(UNREAD):
            waiting = [{"role": "user", "content": text} for text in unread]
            said = [*(said or ()), *waiting]
        return meta, said

    def load_subagent_conversation(
        self, parent: str, name: str, run: int
    ) -> list[dict[str, Any]] | None:
        """What was said in a run, as :meth:`load_subagent_run` gives it."""
        return self.load_subagent_run(parent, name, run)[1]

    def list_subagent_runs(
        self, *, parent: str | None = None, name: str | None = None
    ) -> list[dict[str, Any]]:
        """Return persisted sub-agent run metadata in key order."""
        keys = [
            key
            for key in self.subagent_keys()
            if parent in (None, key.parent) and name in (None, key.name)
        ]
        return [
            {
                "parent": key.parent,
                "name": key.name,
                "run": key.run,
                "job_id": meta.get("job_id") if isinstance(meta, dict) else None,
                "meta": meta,
            }
            for key, meta in self.subagent_metas(keys).items()
        ]

    def find_subagent_run(
        self, job_id: str, *, parent: str | None = None
    ) -> dict[str, Any] | None:
        """Return the persisted run carrying an exact job identifier."""
        if not job_id:
            return None
        for row in self.list_subagent_runs(parent=parent):
            if row.get("job_id") == job_id:
                return row
        return None
