"""Copy what a session store keeps beside its events for graph split / merge."""

from collections import deque
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import suppress
from pathlib import Path
from shutil import copy2
from types import MappingProxyType
from typing import Any
from uuid import uuid4

import kohakuterrarium.session.store.lifecycle.tables as _tables
from kohakuterrarium.core.conversation.file_note import UNREADABLE
from kohakuterrarium.core.memory.team.board import ROW_PREFIX
from kohakuterrarium.llm.media.stored import (
    DELETED_SUFFIX,
    INCOMING_FOLDER,
    artifacts_dir_for,
    artifacts_folder,
    deleted_state,
    is_incoming,
    put_artifact,
    state,
    was_deleted,
)
from kohakuterrarium.session.job_reaper import REAPED_PREFIX
from kohakuterrarium.session.repair.note import add_file_note
from kohakuterrarium.session.run_state import RUN_PREFIX
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.joined.state import retarget_trigger
from kohakuterrarium.session.store.records.conversation.snapshot import (
    forget_conversation,
    is_checkpoint_key,
    saved_agents,
)
from kohakuterrarium.session.store.records.plugin_state import (
    PLUGIN_STATE_PREFIX,
    plugin_state_agents,
    plugin_state_prefix,
)
from kohakuterrarium.session.store.records.rooms import (
    DECIDED_PREFIX,
    READ_PREFIX,
)
from kohakuterrarium.session.store.records.state_rows import is_of_one_file
from kohakuterrarium.session.store.team.steps import (
    ROWS as TEAM_ROWS,
    STEP_PREFIX,
    renamed_step,
)
from kohakuterrarium.session.vault.io import (
    READ_CHUNK,
    key_text,
    read_prefix,
    read_values,
    scan_keys,
    write_rows,
)
from kohakuterrarium.terrarium.session.event_ids import (
    EventIdMap,
    remap_row,
)
from kohakuterrarium.session.store.records.run_facts import line_of, with_line
from kohakuterrarium.terrarium.session.plugin_state import copy_plugin_state
from kohakuterrarium.terrarium.session.renames import renamed
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.deferred import deferred

logger = get_logger(__name__)

lines_of = deferred("kohakuterrarium.session.conversation.older.rows:lines_of")

RENAMES_KEY = "channel_renames"
# Tables with a copy rule of their own; every other one is copied key by key.
_RULED_TABLES = frozenset(
    {
        "meta",
        "state",
        "event_paths",
        "events",
        "channels",
        "subagents",
        "jobs",
        "conversation",
        "messages",
    }
)
# State keys that name their agent after one of these.
_OWNER_PREFIXES = (RUN_PREFIX, REAPED_PREFIX, "attach_seq:")
# Plugin state without a creature, which any creature's plugin falls back to.
_UNSCOPED_PLUGIN_PREFIX = "plugin:"
# Keys that never name a creature, whatever stands in them. Two boards of team
# notes that become one are joined by the graph (core/memory/team).
_UNOWNED_PREFIXES = (
    _UNSCOPED_PLUGIN_PREFIX,
    ROW_PREFIX,
    READ_PREFIX,
    DECIDED_PREFIX,
    *TEAM_ROWS,
)


class RecordCopy:
    """Copy the state, conversations, channels, runs, artifacts and other tables.

    A state key, a row of a further table and an artifact file need no rule of
    their own. Rows whose key has a record key as one of its ``:`` parts are
    that creature's; any other row fills a gap, so its key must be unique.

    :meth:`warm` copies the bulky append-only parts ahead of time in small
    pieces; :meth:`finish` completes the copy and is correct on its own.
    ``renames`` maps record keys of ``src`` to the ones they get in ``dst``.
    """

    def __init__(
        self,
        src: SessionStore,
        dst: SessionStore,
        renames: Mapping[str, str] | None = None,
    ) -> None:
        self.src = src
        self.dst = dst
        self._renames = renames or {}
        self._channels = ChannelCopy(src, dst)
        self._artifacts = ArtifactCopy(src, dst)

    def reopened(self, dst: SessionStore) -> None:
        """Continue into ``dst``, the same file opened again."""
        self.dst = self._channels.dst = self._artifacts.dst = dst

    def warm(self) -> Iterator[None]:
        """Yield after each bounded piece of work (blocking)."""
        yield from self._channels.warm()
        yield from _warm_subagents(self.src, self.dst, self._renames)
        yield from _warm_tables(self.src, self.dst, self._renames)
        yield from self._artifacts.warm()

    def finish(
        self,
        live: Iterable[str],
        event_ids: dict[str, EventIdMap],
        *,
        duplicate: bool,
    ) -> None:
        """Bring ``dst`` up to date with everything ``src`` holds.

        ``live`` names the creatures moving with ``src``, as ``src`` calls
        them: its rows replace theirs in ``dst``. Rows of any other agent only
        fill gaps, and so do rows no agent owns. ``duplicate`` marks ``dst`` as
        an independent copy of the whole session, which also takes plugin state
        saved without its creature. The others still copy when a part fails, and
        a note in the chat says what is missing and names the file of ``src``.
        """
        names = list(dict.fromkeys(live))
        src, dst = self.src, self.dst
        where = (src, dst, self._renames)
        parts: tuple[tuple[str, Callable[[], Any]], ...] = (
            ("plugin state", lambda: _copy_plugin_state(*where, names)),
            ("agent state", lambda: _copy_state(*where, names, duplicate)),
            ("conversations", lambda: _copy_conversations(*where, names, event_ids)),
            ("channel messages", self._channels.finish),
            ("sub-agent runs", lambda: _copy_subagents(*where, names)),
            ("jobs", lambda: _copy_jobs(src, dst)),
            ("other tables", lambda: _copy_tables(*where, names)),
            ("artifacts", self._artifacts.finish),
        )
        failed = []
        for what, copy in parts:
            try:
                copy()
            except Exception:
                failed.append(what)
                logger.warning(
                    "Failed to migrate session records",
                    records=what,
                    source=str(src.path),
                    destination=str(dst.path),
                    exc_info=True,
                )
        if failed:
            agent = renamed(names[0], self._renames) if names else None
            others = len([what for what in failed if what != "conversations"])
            add_file_note(
                dst,
                UNREADABLE,
                agent=agent,
                file=str(src.path),
                others=others,
                conversation="conversations" in failed,
            )


def _owner(key: str, agents: list[str]) -> tuple[str, str, str] | None:
    """The agent a key belongs to, with the text before and after its name."""
    known = next((p for p in _OWNER_PREFIXES if key.startswith(p)), "")
    for before in dict.fromkeys((known, "")):
        rest = key[len(before) :]
        for name in agents:
            if rest == name or rest.startswith(f"{name}:"):
                return name, before, rest[len(name) :]
    for name in agents:
        at = f":{key}:".find(f":{name}:")
        if at > 0:
            return name, key[:at], key[at + len(name) :]
    return None


def _is_own_state(owner: tuple[str, str, str] | None) -> bool:
    """Whether the key starts with its agent, rather than only mentioning it."""
    return owner is not None and owner[1] in ("", *_OWNER_PREFIXES)


def _agents(store: SessionStore, names: Iterable[str]) -> list[str]:
    """Every agent with rows in ``store``, longest name first."""
    found = [
        *names,
        *store.event_namespaces(),
        *saved_agents(store),
    ]
    return sorted(dict.fromkeys(found), key=len, reverse=True)


def _copy_plugin_state(
    src: SessionStore, dst: SessionStore, renames: Mapping[str, str], names: list[str]
) -> None:
    hidden = src.joined.hidden_names()
    previous = {
        renamed(agent, renames): agent
        for agent in _agents(
            src, [*names, *plugin_state_agents(map(key_text, scan_keys(src.state)))]
        )
        if agent not in hidden
    }
    moving = [
        target
        for target, agent in previous.items()
        if agent in names or not scan_keys(dst.state, plugin_state_prefix(target))
    ]
    copy_plugin_state(src, dst, moving, previous)


def _state_rows(
    store: SessionStore, names: Iterable[str]
) -> dict[str, tuple[str, str, str] | None]:
    """Copyable state keys of ``store`` with the owner of each."""
    hidden = store.joined.hidden_names()
    agents = _agents(store, [*names, *hidden])
    rows = {
        key: None if key.startswith(_UNOWNED_PREFIXES) else _owner(key, agents)
        for key in map(key_text, scan_keys(store.state))
        if not key.startswith(PLUGIN_STATE_PREFIX)
        and not is_checkpoint_key(key)
        and not is_of_one_file(key)
    }
    return {
        key: owner
        for key, owner in rows.items()
        if owner is None or owner[0] not in hidden
    }


def _copy_state(
    src: SessionStore,
    dst: SessionStore,
    renames: Mapping[str, str],
    names: list[str],
    duplicate: bool,
) -> None:
    incoming = _state_rows(src, names)
    replaced = {renamed(name, renames) for name in names}
    present = _state_rows(dst, replaced)
    # One creature's own state is replaced or kept as a whole.
    whole = {key: owner[0] for key, owner in present.items() if _is_own_state(owner)}
    settled = set(whole.values())
    wanted = []
    for key, owner in incoming.items():
        if owner is None:
            unscoped = key.startswith(_UNSCOPED_PLUGIN_PREFIX)
            if key not in present and (duplicate or not unscoped):
                wanted.append(key)
            continue
        name, before, after = owner
        target = renamed(name, renames)
        held = (
            target in settled
            if _is_own_state(owner)
            else f"{before}{target}{after}" in present
        )
        if name in names or not held:
            wanted.append(key)
    rows = {}
    for key, value in read_values(src.state, wanted, what="agent state"):
        if (owner := incoming[key]) is not None:
            name, before, after = owner
            target = renamed(name, renames)
            key = f"{before}{target}{after}"
            if target != name and after == ":triggers" and isinstance(value, list):
                value = [retarget_trigger(item, name, target) for item in value]
        elif key.startswith(STEP_PREFIX):
            value = renamed_step(value, renames)
        rows[key] = value
    if rows:
        dst.state.put_many(list(rows.items()))
    kept = {
        f"{owner[1]}{renamed(owner[0], renames)}{owner[2]}"
        for owner in incoming.values()
        if owner is not None
    }
    for key, name in whole.items():
        if name in replaced and key not in kept:
            dst.state.delete(key)


def _copy_conversations(
    src: SessionStore,
    dst: SessionStore,
    renames: Mapping[str, str],
    names: list[str],
    event_ids: dict[str, EventIdMap],
) -> None:
    """Copy the rows of every conversation under their numbers."""
    present = set(saved_agents(dst))
    hidden = src.joined.hidden_names()
    for agent in saved_agents(src):
        target = renamed(agent, renames)
        if agent in hidden or (agent not in names and target in present):
            continue
        ids = event_ids.get(agent) or EventIdMap()
        forget_conversation(dst, target)
        for number, row in lines_of(src, agent).heads(agent, oldest_first=True):
            if isinstance(row, dict):
                dst.lines.copy(target, number, remap_row(row, ids))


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


def _warm_subagents(
    src: SessionStore, dst: SessionStore, renames: Mapping[str, str]
) -> Iterator[None]:
    """Copy the runs whose number ``dst`` does not use."""
    taken = {(r["parent"], r["name"], r["run"]) for r in dst.list_subagent_runs()}
    for row in src.list_subagent_runs():
        parent, run = renamed(row["parent"], renames), f"{row['name']}:{row['run']}"
        is_taken = (parent, row["name"], row["run"]) in taken
        # One with a beginning of its creature waits for the rows of that.
        if not is_taken and not src.run_lines.is_forked(line_of(row["meta"])):
            _copy_run(src, f"{row['parent']}:{run}", dst, f"{parent}:{run}", renames)
            yield


def _copy_subagents(
    src: SessionStore, dst: SessionStore, renames: Mapping[str, str], names: list[str]
) -> None:
    """Copy runs; a run whose number is taken by another run gets the next one."""
    present = {
        (row["parent"], row["name"], row["run"]): row["meta"]
        for row in dst.list_subagent_runs()
    }
    dst.reserve_subagent_runs(src, lambda parent: renamed(parent, renames))
    for row in src.list_subagent_runs():
        name, run, live = row["name"], row["run"], row["parent"] in names
        source = f"{row['parent']}:{name}:{run}"
        parent = renamed(row["parent"], renames)
        held = present.get((parent, name, run))
        if held is not None and not _same_run(held, row["meta"]):
            following = dst.next_subagent_run(parent, name)
            if live:
                # A live parent addresses its runs by number, so the other moves.
                _copy_run(
                    dst, f"{parent}:{name}:{run}", dst, f"{parent}:{name}:{following}"
                )
            else:
                run = following
        elif held is not None and not live:
            continue
        _copy_run(src, source, dst, f"{parent}:{name}:{run}", renames)
    _copy_inherited_runs(src, dst, renames)


def _copy_inherited_runs(
    src: SessionStore, dst: SessionStore, renames: Mapping[str, str]
) -> None:
    """Give a bud the runs of its beginning where that is a copy of its own."""
    for bud, begun in src.beginnings().items():
        target = renamed(bud, renames)
        if dst.beginning_of(target) is not None:
            continue
        for role, end in begun.runs.items():
            for run in range(end):
                if dst.load_subagent_meta(target, role, run) is None:
                    where = f"{role}:{run}"
                    _copy_run(src, f"{bud}:{where}", dst, f"{target}:{where}", renames)


def _same_run(held: Any, incoming: Any) -> bool:
    if isinstance(held, dict) and isinstance(incoming, dict):
        job = held.get("job_id")
        if job and incoming.get("job_id"):
            return job == incoming["job_id"]
    return held == incoming


def _copy_run(
    src: SessionStore,
    source: str,
    dst: SessionStore,
    destination: str,
    renames: Mapping[str, str] = MappingProxyType({}),
) -> None:
    """Copy what is known of a run, and what was said in it when that is another file."""
    rows = {
        f"{destination}:{part}": value
        for part in ("meta", "conversation")
        if (value := src.subagents.get(f"{source}:{part}")) is not None
    }
    meta, held = (
        src.subagents.get(f"{source}:meta"),
        dst.subagents.get(f"{destination}:meta"),
    )
    if src is not dst and (line := line_of(meta)):
        known = line_of(held) if held and _same_run(held, meta) else ""
        lines = dst.run_lines
        into = lines.carry(
            src.run_lines,
            line,
            known or lines.a_name_like(line),
            lambda name: renamed(name, renames),
        )
        rows[f"{destination}:meta"] = with_line(meta, into)
    if held is None or held != rows.get(f"{destination}:meta"):
        write_rows(dst.subagents, rows.items(), what="sub-agent run")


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


def _table_moves(
    src: SessionStore,
    dst: SessionStore,
    renames: Mapping[str, str],
    names: Iterable[str],
) -> Iterator[tuple[str, dict[str, tuple[str, str, str]]]]:
    """Per further table, the rows to copy: key → (new key, agent, its new name)."""
    hidden = src.joined.hidden_names()
    agents = _agents(src, [*names, *hidden])
    for table in _tables.TABLE_NAMES:
        if table in _RULED_TABLES:
            continue
        present = set(map(key_text, scan_keys(getattr(dst, table))))
        moves = {}
        for key in map(key_text, scan_keys(getattr(src, table))):
            name, before, after = _owner(key, agents) or ("", key, "")
            target = renamed(name, renames)
            moved = f"{before}{target}{after}"
            if name not in hidden and (name in names or moved not in present):
                moves[key] = (moved, name, target)
        yield table, moves


def _move_rows(
    src: SessionStore,
    dst: SessionStore,
    table: str,
    moves: Mapping[str, tuple[str, str, str]],
    keys: list[str],
) -> None:
    rows = []
    for key, value in read_values(getattr(src, table), keys, what=table):
        moved, name, target = moves[key]
        if target != name and isinstance(value, dict) and value.get("agent") == name:
            value = {**value, "agent": target}
        rows.append((moved, value))
    write_rows(getattr(dst, table), rows, what=table)


def _warm_tables(
    src: SessionStore, dst: SessionStore, renames: Mapping[str, str]
) -> Iterator[None]:
    """Copy the agents' rows whose key ``dst`` does not use.

    A row no agent owns may still change, and only fills a gap at the end.
    """
    for table, moves in _table_moves(src, dst, renames, ()):
        keys = [key for key, (_, name, _) in moves.items() if name]
        for start in range(0, len(keys), READ_CHUNK):
            _move_rows(src, dst, table, moves, keys[start : start + READ_CHUNK])
            yield


def _copy_tables(
    src: SessionStore, dst: SessionStore, renames: Mapping[str, str], names: list[str]
) -> None:
    for table, moves in _table_moves(src, dst, renames, names):
        _move_rows(src, dst, table, moves, list(moves))


class ArtifactCopy:
    """Copy every artifact file whose relative path ``dst`` does not use.

    A file that one of two sessions deleted stays when the other has it. ``same`` says
    that both are one session: what either deleted is gone.
    """

    def __init__(
        self, src: SessionStore, dst: SessionStore, *, same: bool = False
    ) -> None:
        self._root = artifacts_folder(Path(src.path))
        self._same = same
        self.dst = dst
        # The state of each source file when it was copied.
        self._copied: dict[str, tuple[int, int]] = {}

    def warm(self) -> Iterator[None]:
        if not self._root.is_dir():
            return
        into = artifacts_dir_for(Path(self.dst.path))
        for item in self._root.rglob("*"):
            name = item.relative_to(self._root).as_posix()
            if not item.is_file() or is_incoming(name):
                continue
            stat = item.stat()
            now = (stat.st_size, stat.st_mtime_ns)
            if self._copied.get(name) == now or not self._is_wanted(name, into):
                continue
            partial = into / INCOMING_FOLDER / uuid4().hex
            partial.parent.mkdir(parents=True, exist_ok=True)
            copy2(item, partial)
            put_artifact(into, name, partial)
            self._copied[name] = now
            yield

    def _is_wanted(self, name: str, into: Path) -> bool:
        """Whether ``dst`` takes the file ``name``, or the mark of a deleted one."""
        file = name.removesuffix(DELETED_SUFFIX)
        gone, there = was_deleted(into, file), (into / file).is_file()
        if name != file:
            if gone or not there or file in self._copied:
                return True
            was = deleted_state(self._root, file)
            return self._same and was in (None, state(into / file))
        if was_deleted(self._root, file):
            return False
        if gone and self._same:
            was = deleted_state(into, file)
            return was not in (None, state(self._root / file))
        return gone or not there or file in self._copied

    def finish(self) -> None:
        for _ in self.warm():
            pass
        with suppress(OSError):
            (artifacts_folder(Path(self.dst.path)) / INCOMING_FOLDER).rmdir()
