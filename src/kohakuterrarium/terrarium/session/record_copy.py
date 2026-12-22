"""Copy what a session store keeps beside its events for graph split / merge."""

from collections.abc import Callable, Iterable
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


def copy_records(
    src: SessionStore,
    dst: SessionStore,
    live: Iterable[str],
    event_ids: dict[str, EventIdMap],
    *,
    duplicate: bool,
) -> None:
    """Copy agent state, channels, runs, jobs, rollups and artifacts into ``dst``.

    ``live`` names the creatures moving with ``src``: its rows replace theirs in
    ``dst``. Rows of any other agent only fill gaps. ``duplicate`` marks ``dst``
    as an independent copy of the whole session, which also takes the rows no
    agent owns. A part that fails is logged and the others still copy.
    """
    names = list(dict.fromkeys(live))
    parts: tuple[tuple[str, Callable[[], Any]], ...] = (
        ("plugin state", lambda: _copy_plugin_state(src, dst, names)),
        ("agent state", lambda: _copy_state(src, dst, names, event_ids, duplicate)),
        ("conversations", lambda: _copy_conversations(src, dst, names, event_ids)),
        ("channel messages", lambda: _copy_channels(src, dst)),
        ("sub-agent runs", lambda: _copy_subagents(src, dst, names)),
        ("jobs", lambda: _copy_jobs(src, dst)),
        ("turn rollups", lambda: _copy_rollups(src, dst, names)),
        ("artifacts", lambda: _copy_artifacts(src, dst)),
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


def _channel_rows(store: SessionStore) -> dict[str, list[tuple[int, dict]]]:
    """Messages by physical channel name, in sequence order."""
    channels: dict[str, list[tuple[int, dict]]] = {}
    store.channels.flush_cache()
    for key, value in read_prefix(store.channels, what="channel message"):
        name, separator, seq = key_text(key).rpartition(":m")
        if separator and seq.isascii() and seq.isdigit():
            channels.setdefault(name, []).append((int(seq), value))
    for rows in channels.values():
        rows.sort(key=lambda row: row[0])
    return channels


def _message_identity(row: Any) -> str:
    """What two copies of one message share: its id, or the timestamped row."""
    message_id = row.get("message_id") if isinstance(row, dict) else None
    return str(message_id) if message_id else repr(row)


def _copy_channels(src: SessionStore, dst: SessionStore) -> None:
    """Append the messages ``dst`` lacks and carry the renames that index them."""
    present = _channel_rows(dst)
    positions: dict[str, list[tuple[int, int]]] = {}
    for name, rows in _channel_rows(src).items():
        known = present.get(name, [])
        shared = 0
        for (_, old), (_, new) in zip(known, rows):
            if old != new:
                break
            shared += 1
        placed = [
            (seq, dst_seq) for (seq, _), (dst_seq, _) in zip(rows[:shared], known)
        ]
        held = {_message_identity(row): seq for seq, row in known[shared:]}
        fresh = []
        for seq, row in rows[shared:]:
            same = held.get(_message_identity(row))
            if same is None:
                fresh.append((seq, row))
            else:
                placed.append((seq, same))
        appended = dst.append_channel_messages(name, [row for _, row in fresh])
        placed.extend(zip((seq for seq, _ in fresh), appended))
        positions[name] = sorted(placed)
    _copy_renames(src, dst, positions)


def _copy_renames(
    src: SessionStore, dst: SessionStore, positions: dict[str, list[tuple[int, int]]]
) -> None:
    incoming = src.meta.get(RENAMES_KEY) or []
    known = list(dst.meta.get(RENAMES_KEY) or [])
    merged = list(known)
    for record in incoming:
        before = [
            place
            for seq, place in positions.get(record["old"], [])
            if seq < record["upto"]
        ]
        moved = {**record, "upto": max(before) + 1 if before else 0}
        if moved not in known:
            merged.append(moved)
    if merged != known:
        dst.meta[RENAMES_KEY] = merged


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


def _copy_artifacts(src: SessionStore, dst: SessionStore) -> None:
    """Copy every artifact file whose relative path ``dst`` does not use."""
    path = Path(src.path)
    root = path.parent / f"{path.stem}.artifacts"
    if not root.is_dir():
        return
    into = artifacts_dir_for(Path(dst.path))
    for item in root.rglob("*"):
        target = into / item.relative_to(root)
        if item.is_file() and not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            copy2(item, target)
