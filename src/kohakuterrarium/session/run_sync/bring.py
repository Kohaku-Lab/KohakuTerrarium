"""Add the sub-agent runs of another file to a session."""

from collections.abc import Iterable
from pathlib import Path
from tempfile import SpooledTemporaryFile
from typing import Any

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.subagents import RunKey

# A larger conversation goes by way of a file on the disk.
_IN_MEMORY = 1024 * 1024


class RunsHeld:
    """Tells which runs a session has, whatever numbers they have elsewhere."""

    def __init__(self, metas: Iterable[tuple[RunKey, Any]]) -> None:
        self._jobs: set[str] = set()
        self._times: set[tuple[str, str, Any]] = set()
        for key, meta in metas:
            meta = meta if isinstance(meta, dict) else {}
            if job := meta.get("job_id"):
                self._jobs.add(str(job))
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
                key, meta.get("job_id"), meta.get("ts")
            ):
                _copy(source, key, meta, store, store.free_subagent_run(*key[:2]))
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
        _copy(store, key, held, store, store.free_subagent_run(*key[:2]))


def _copy(
    source: SessionStore,
    key: RunKey,
    meta: dict[str, Any],
    into: SessionStore,
    to: RunKey,
) -> None:
    said = f"{key.prefix}:conversation"
    with SpooledTemporaryFile(max_size=_IN_MEMORY) as talk:
        if not source.subagents.exists(said):
            into.keep_subagent(to, meta)
            return
        source.subagents.get_to_file(said, talk)
        talk.seek(0)
        into.keep_subagent(to, meta, talk)


__all__ = ["RunsHeld", "bring_runs", "make_room"]
