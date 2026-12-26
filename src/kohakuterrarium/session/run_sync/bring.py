"""Add the sub-agent runs of another file to a session."""

from collections.abc import Iterable
from pathlib import Path
from typing import Any
from uuid import uuid4

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.subagents import (
    RunKey,
    line_of,
    with_line,
)


class RunsHeld:
    """Tells which runs a session has, whatever numbers they have elsewhere."""

    def __init__(self, metas: Iterable[tuple[RunKey, Any]]) -> None:
        self._jobs: set[str] = set()
        self._times: set[tuple[str, str, Any]] = set()
        for key, meta in metas:
            meta = meta if isinstance(meta, dict) else {}
            if job := line_of(meta):
                self._jobs.add(job)
            self._times.add((key.parent, key.name, meta.get("ts")))

    @classmethod
    def of(cls, store: SessionStore) -> "RunsHeld":
        """The runs in ``store``."""
        return cls(store.subagent_metas(store.subagent_keys()).items())

    def has(self, key: RunKey, job: Any, ts: Any) -> bool:
        """Whether the run is one of them; its job tells, or its time without one."""
        if job:
            return str(job) in self._jobs
        return (key.parent, key.name, ts) in self._times


def bring_runs(store: SessionStore, path: str | Path) -> bool:
    """Add the runs in the file ``path`` that ``store`` does not have (blocking).

    Each gets a number of its own here and keeps its job, by which it is found.
    Returns whether anything was added.
    """
    source = SessionStore.open_readonly(path)
    try:
        held, added = RunsHeld.of(store), False
        for key, meta in source.subagent_metas(source.subagent_keys()).items():
            if isinstance(meta, dict) and not held.has(
                key, line_of(meta), meta.get("ts")
            ):
                with store.as_one():
                    line = _bring_said(source, key, meta, store)
                    to = store.free_subagent_run(*key[:2])
                    store.keep_subagent(to, with_line(meta, line) if line else meta)
                added = True
        return added
    finally:
        source.close(update_status=False)


def make_room(store: SessionStore, key: RunKey, meta: dict[str, Any]) -> None:
    """Move the run that has the number of another one, ``meta``, to a free number."""
    held = store.load_subagent_meta(*key)
    if not isinstance(held, dict):
        return
    if held.get("job_id") and meta.get("job_id") not in (None, held["job_id"]):
        store.keep_subagent(store.free_subagent_run(*key[:2]), held)


def _bring_said(
    source: SessionStore, key: RunKey, meta: dict[str, Any], store: SessionStore
) -> str:
    """Take over what was said in a run; the name of its rows here, if there are any."""
    lines, line = store.run_lines, line_of(meta) or f"{key.name}_{uuid4().hex}"
    line = lines.carry(source.run_lines, line, lines.a_name_like(line))
    if not lines.last(line):
        if not (said := source.load_subagent_conversation(*key)):
            return ""
        lines.follow(line, said)
    return line


__all__ = ["RunsHeld", "bring_runs", "make_room"]
