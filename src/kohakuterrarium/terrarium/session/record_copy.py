"""Copy what a session store keeps beside its events for graph split / merge."""

from collections import deque
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from shutil import copy2
from typing import Any

from kohakuterrarium.modules.plugin.base import plugin_state_prefix
from kohakuterrarium.session.job_reaper import REAPED_PREFIX
from kohakuterrarium.session.run_state import RUN_PREFIX
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.counters import (
    EXACT_EVENT_ID_KEY,
    MAX_EVENT_ID_KEY,
)
from kohakuterrarium.session.store.events.digest_store import is_digest_key
from kohakuterrarium.session.store.records.artifacts import artifacts_dir_for
from kohakuterrarium.session.store.records.resume_point import POINT_KEY
from kohakuterrarium.session.vault.io import (
    READ_CHUNK,
    copy_rows,
    key_text,
    read_prefix,
    read_values,
    scan_keys,
    write_rows,
)
from kohakuterrarium.terrarium.session.event_ids import (
    EventIdMap,
    remap_messages,
    remap_state,
)
from kohakuterrarium.terrarium.session.plugin_state import copy_plugin_state
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

RENAMES_KEY = "channel_renames"
# The one session-wide setting every merged creature shares.
_SHARED_STATE_KEYS = frozenset({"embedding_config"})
# State that describes one file's own event log or its last close.
_FILE_STATE_KEYS = frozenset({MAX_EVENT_ID_KEY, EXACT_EVENT_ID_KEY, POINT_KEY})
# Text already flushed into the event log before a copy.
_FLUSHED_SUFFIX = "open_text"


class RecordCopy:
    """Copy agent state, channels, runs, jobs, rollups and artifacts.

    :meth:`warm` copies the bulky append-only parts ahead of time in small
    pieces; :meth:`finish` completes the copy and is correct on its own.
    """

    def __init__(self, src: SessionStore, dst: SessionStore) -> None:
        self.src = src
        self.dst = dst
        self._channels = ChannelCopy(src, dst)
        self._artifacts = ArtifactCopy(src, dst)

    def reopened(self, dst: SessionStore) -> None:
        """Continue into ``dst``, the same file opened again."""
        self.dst = self._channels.dst = self._artifacts.dst = dst

    def warm(self) -> Iterator[None]:
        """Yield after each bounded piece of work (blocking)."""
        yield from self._channels.warm()
        yield from _warm_subagents(self.src, self.dst)
        yield from self._artifacts.warm()

    def finish(
        self,
        live: Iterable[str],
        event_ids: dict[str, EventIdMap],
        *,
        duplicate: bool,
    ) -> None:
        """Bring ``dst`` up to date with everything ``src`` holds.

        ``live`` names the creatures moving with ``src``: its rows replace
        theirs in ``dst``. Rows of any other agent only fill gaps.
        ``duplicate`` marks ``dst`` as an independent copy of the whole
        session, which also takes the rows no agent owns. A part that fails is
        logged and the others still copy.
        """
        src, dst = self.src, self.dst
        names = list(dict.fromkeys(live))
        parts: tuple[tuple[str, Callable[[], Any]], ...] = (
            ("plugin state", lambda: _copy_plugin_state(src, dst, names)),
            ("agent state", lambda: _copy_state(src, dst, names, event_ids, duplicate)),
            ("conversations", lambda: _copy_conversations(src, dst, names, event_ids)),
            ("channel messages", self._channels.finish),
            ("sub-agent runs", lambda: _copy_subagents(src, dst, names)),
            ("jobs", lambda: _copy_jobs(src, dst)),
            ("turn rollups", lambda: _copy_rollups(src, dst, names)),
            ("artifacts", self._artifacts.finish),
        )
        for what, copy in parts:
            try:
                copy()
            except Exception:
                logger.warning(
                    "Failed to migrate session records",
                    records=what,
                    source=str(src.path),
                    destination=str(dst.path),
                    exc_info=True,
                )


def _owner(key: str, agents: list[str]) -> tuple[str, str] | None:
    """The agent a state key belongs to and the key's suffix, longest name first."""
    for name in agents:
        if key.startswith(f"{name}:"):
            return name, key[len(name) + 1 :]
        if key in (f"{RUN_PREFIX}{name}", f"{REAPED_PREFIX}{name}"):
            return name, ""
        if key.startswith(f"attach_seq:{name}:"):
            return name, ""
    return None


def _agents(store: SessionStore, names: list[str]) -> list[str]:
    """Every agent with rows in ``store``, longest name first."""
    found = [
        *names,
        *store.event_namespaces(),
        *map(key_text, scan_keys(store.conversation)),
    ]
    return sorted(dict.fromkeys(found), key=len, reverse=True)


def _copy_plugin_state(src: SessionStore, dst: SessionStore, names: list[str]) -> None:
    others = [
        agent
        for agent in _agents(src, names)
        if agent not in names and not scan_keys(dst.state, plugin_state_prefix(agent))
    ]
    copy_plugin_state(src, dst, [*names, *others])


def _state_rows(
    store: SessionStore, agents: list[str]
) -> dict[str, tuple[str, str] | None]:
    """Copyable state keys of ``store`` with the owner of each."""
    return {
        key: _owner(key, agents)
        for key in map(key_text, scan_keys(store.state))
        if not is_digest_key(key)
        and key not in _FILE_STATE_KEYS
        and not key.endswith(f":{_FLUSHED_SUFFIX}")
    }


def _copy_state(
    src: SessionStore,
    dst: SessionStore,
    names: list[str],
    event_ids: dict[str, EventIdMap],
    duplicate: bool,
) -> None:
    incoming = _state_rows(src, _agents(src, names))
    present = _state_rows(dst, _agents(dst, names))
    settled = {owner[0] for owner in present.values() if owner is not None}
    wanted = []
    for key, owner in incoming.items():
        if owner is None:
            if key not in present and (duplicate or key in _SHARED_STATE_KEYS):
                wanted.append(key)
        elif owner[0] in names or owner[0] not in settled:
            wanted.append(key)
    rows = []
    for key, value in read_values(src.state, wanted, what="agent state"):
        owner = incoming[key]
        if owner is not None:
            ids = event_ids.get(owner[0]) or EventIdMap()
            value = remap_state(owner[1], value, ids)
        rows.append((key, value))
    if rows:
        dst.state.put_many(rows)
    for key, owner in present.items():
        if owner is not None and owner[0] in names and key not in incoming:
            dst.state.delete(key)


def _copy_conversations(
    src: SessionStore,
    dst: SessionStore,
    names: list[str],
    event_ids: dict[str, EventIdMap],
) -> None:
    present = set(map(key_text, scan_keys(dst.conversation)))
    for key in map(key_text, scan_keys(src.conversation)):
        if key in names or key not in present:
            ids = event_ids.get(key) or EventIdMap()
            dst.conversation[key] = remap_messages(src.conversation[key], ids)


def _message_identity(row: Any) -> str:
    """What two copies of one message share: its id, or the timestamped row."""
    message_id = row.get("message_id") if isinstance(row, dict) else None
    return str(message_id) if message_id else repr(row)


class _Channel:
    """Copy position of one physical channel."""

    def __init__(self, held: Iterable[tuple[int, Any]]) -> None:
        self.next = 0
        # Source sequence → destination sequence, in source order.
        self.placed: list[tuple[int, int]] = []
        # Destination messages not yet matched to a source message.
        self.held: dict[str, deque[int]] = {}
        for seq, row in held:
            self.held.setdefault(_message_identity(row), deque()).append(seq)


class ChannelCopy:
    """Append the messages ``dst`` lacks and carry the renames that index them."""

    def __init__(self, src: SessionStore, dst: SessionStore) -> None:
        self.src = src
        self.dst = dst
        self._channels: dict[str, _Channel] = {}
        self._dst_ends: dict[str, int] | None = None

    def warm(self) -> Iterator[None]:
        """Copy up to where ``src`` ends now, one bounded piece at a time."""
        if self._dst_ends is None:
            self._dst_ends = self.dst.channel_ends()
        for name, end in self.src.channel_ends().items():
            at = self._channels.get(name)
            if at is None:
                held = self.dst.channel_rows(name, 0, self._dst_ends.get(name, 0))
                at = self._channels[name] = _Channel(held)
            while at.next < end:
                self._copy(name, at, min(end, at.next + READ_CHUNK))
                yield

    def finish(self) -> None:
        for _ in self.warm():
            pass
        self._copy_renames()

    def _copy(self, name: str, at: _Channel, stop: int) -> None:
        fresh = []
        for seq, row in self.src.channel_rows(name, at.next, stop):
            same = at.held.get(_message_identity(row))
            if same:
                at.placed.append((seq, same.popleft()))
            else:
                fresh.append((seq, row))
        appended = self.dst.append_channel_messages(name, [r for _, r in fresh])
        at.placed.extend(zip((seq for seq, _ in fresh), appended))
        at.next = stop

    def _copy_renames(self) -> None:
        incoming = self.src.meta.get(RENAMES_KEY) or []
        known = list(self.dst.meta.get(RENAMES_KEY) or [])
        merged = list(known)
        for record in incoming:
            at = self._channels.get(record["old"])
            before = [
                place
                for seq, place in (at.placed if at is not None else ())
                if seq < record["upto"]
            ]
            moved = {**record, "upto": max(before) + 1 if before else 0}
            if moved not in known:
                merged.append(moved)
        if merged != known:
            self.dst.meta[RENAMES_KEY] = merged


def _warm_subagents(src: SessionStore, dst: SessionStore) -> Iterator[None]:
    """Copy the runs whose number ``dst`` does not use."""
    taken = {(r["parent"], r["name"], r["run"]) for r in dst.list_subagent_runs()}
    for row in src.list_subagent_runs():
        if (row["parent"], row["name"], row["run"]) not in taken:
            run = f"{row['parent']}:{row['name']}:{row['run']}"
            _copy_run(src, run, dst, run)
            yield


def _copy_subagents(src: SessionStore, dst: SessionStore, names: list[str]) -> None:
    """Copy runs; a run whose number is taken by another run gets the next one."""
    present = {
        (row["parent"], row["name"], row["run"]): row["meta"]
        for row in dst.list_subagent_runs()
    }
    dst.reserve_subagent_runs(src)
    for row in src.list_subagent_runs():
        parent, name, run = row["parent"], row["name"], row["run"]
        source = f"{parent}:{name}:{run}"
        held = present.get((parent, name, run))
        if held == row["meta"]:
            continue
        if held is not None and not _same_run(held, row["meta"]):
            if parent in names:
                # A live parent addresses its runs by number, so the other moves.
                moved = f"{parent}:{name}:{dst.next_subagent_run(parent, name)}"
                _copy_run(dst, source, dst, moved)
            else:
                run = dst.next_subagent_run(parent, name)
        elif held is not None and parent not in names:
            continue
        _copy_run(src, source, dst, f"{parent}:{name}:{run}")


def _same_run(held: Any, incoming: Any) -> bool:
    if isinstance(held, dict) and isinstance(incoming, dict):
        job = held.get("job_id")
        if job and incoming.get("job_id"):
            return job == incoming["job_id"]
    return held == incoming


def _copy_run(
    src: SessionStore, source: str, dst: SessionStore, destination: str
) -> None:
    rows = [
        (f"{destination}:{part}", value)
        for part in ("meta", "conversation")
        if (value := src.subagents.get(f"{source}:{part}")) is not None
    ]
    write_rows(dst.subagents, rows, what="sub-agent run")


def _copy_jobs(src: SessionStore, dst: SessionStore) -> None:
    """Copy job records; the later of two records for one job stays."""
    held = dict(read_prefix(dst.jobs, what="job record"))
    rows = [
        (key, value)
        for key, value in read_prefix(src.jobs, what="job record")
        if key not in held or _written_at(value) > _written_at(held[key])
    ]
    write_rows(dst.jobs, rows, what="job record")


def _written_at(record: Any) -> float:
    ts = record.get("ts") if isinstance(record, dict) else None
    return float(ts) if isinstance(ts, (int, float)) else 0.0


def _copy_rollups(src: SessionStore, dst: SessionStore, names: list[str]) -> None:
    present = set(scan_keys(dst.turn_rollup))
    wanted = [
        key
        for key in scan_keys(src.turn_rollup)
        if key not in present or key_text(key).rpartition(":turn:")[0] in names
    ]
    copy_rows(src.turn_rollup, dst.turn_rollup, wanted, what="turn rollup")


class ArtifactCopy:
    """Copy every artifact file whose relative path ``dst`` does not use."""

    def __init__(self, src: SessionStore, dst: SessionStore) -> None:
        path = Path(src.path)
        self._root = path.parent / f"{path.stem}.artifacts"
        self.dst = dst
        # Size and mtime of each source file when it was copied.
        self._copied: dict[Path, tuple[int, int]] = {}

    def warm(self) -> Iterator[None]:
        if not self._root.is_dir():
            return
        into = artifacts_dir_for(Path(self.dst.path))
        for item in self._root.rglob("*"):
            if not item.is_file():
                continue
            name = item.relative_to(self._root)
            stat = item.stat()
            state = (stat.st_size, stat.st_mtime_ns)
            target = into / name
            if self._copied.get(name) == state or (
                name not in self._copied and target.exists()
            ):
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            copy2(item, target)
            self._copied[name] = state
            yield

    def finish(self) -> None:
        for _ in self.warm():
            pass
