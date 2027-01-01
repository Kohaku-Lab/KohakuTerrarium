"""Create independent session forks with event-range and lineage controls."""

import math
import uuid
from collections.abc import Callable, Collection, Mapping
from contextlib import ExitStack
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from kohakuterrarium.session.building import (
    building_name,
    copy_artifacts,
    discard,
    discard_abandoned,
    fold_in,
    place,
)
from kohakuterrarium.session.own.seals import goes_on_as
from kohakuterrarium.session.pearls.record import counts_everywhere, is_by_others
from kohakuterrarium.core.conversation.file_note import NOT_IN_BRANCH
from kohakuterrarium.core.scratchpad import entries_until
from kohakuterrarium.session.repair.mark import SOURCE_KEY
from kohakuterrarium.session.repair.note import add_file_note
from kohakuterrarium.session.store.records.allowed import GRANTED
from kohakuterrarium.llm.media.stored import is_incoming
from kohakuterrarium.session.store.records.plugin_state import stays_when_forked
from kohakuterrarium.session.store.records.guests import GUESTS
from kohakuterrarium.session.store.records.harness import mark_copied
from kohakuterrarium.session.store.records.questions import (
    OPEN_QUESTIONS,
    STOPPED_DRIVES,
)
from kohakuterrarium.session.store.records.conversation.snapshot import (
    is_checkpoint_key,
    saved_agents,
)
from kohakuterrarium.session.store.records.state_rows import is_of_one_file
from kohakuterrarium.session.store.records.run_facts import line_of
from kohakuterrarium.session.errors import ForkNotStableError
from kohakuterrarium.session.history.replay import (
    InvalidBranchViewError,
    _coerce_branch_view,
    resolve_branch_view_strict,
)
from kohakuterrarium.session.store.cut import Cut, agent_of, moment_of
from kohakuterrarium.session.store.events.digest import job_of
from kohakuterrarium.session.store.identity import CACHE_KEY, new_conversation_id
from kohakuterrarium.session.given import GIVEN_KEY
from kohakuterrarium.session.machines.holder import (
    HEARD_BY_KEY,
    REMOVED_KEY,
    TEAM_KEY,
    TEAM_WAS_KEY,
    TOLD_KEY,
)
from kohakuterrarium.session.run_state import LIFECYCLE_KEY, RUN_PREFIX
from kohakuterrarium.session.store.joined.names import JOINED_KEY, MANIFEST_KEY
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.session.store.protocol import SessionStoreLike
from kohakuterrarium.session.store.team.latecomers import meta_without
from kohakuterrarium.session.store.team.steps import is_team_row
from kohakuterrarium.session.store.team.then import left_unsaid, team_then
from kohakuterrarium.session.typed_inputs import TYPED_PREFIX
from kohakuterrarium.session.unread_mail import MAIL_PREFIX, carry_later, with_mail
from kohakuterrarium.session.vault.io import (
    READ_CHUNK,
    copy_rows,
    read_prefix,
    scan_keys,
    write_rows,
)
from kohakuterrarium.session.vault.library import KVault
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# It builds on the store that this module belongs to.
light_event = deferred("kohakuterrarium.session.store.events.light:light_event")
carry_rows = deferred("kohakuterrarium.session.conversation.older.rows:carry_rows")

# Its format, the file it was converted from, its forks, what a resume made of it, which
# manager of the whole KT started it, whether its clock rests, who gave it, its team on other
# machines and whether it was removed from that, what its machine told of it and who hears its
# channels, who visits it from outside,
# what it asks the user, and whether it runs.
_PARENT_ONLY_META = frozenset(
    {
        "format_version",
        SOURCE_KEY,
        "forked_children",
        "resume_successor",
        "started_by",
        "clock_rests",
        GIVEN_KEY,
        "lent_name",
        TEAM_KEY,
        TEAM_WAS_KEY,
        REMOVED_KEY,
        TOLD_KEY,
        HEARD_BY_KEY,
        GUESTS,
        OPEN_QUESTIONS,
        STOPPED_DRIVES,
        LIFECYCLE_KEY,
    }
)


# What tells which branch an event is on.
_PLACE_FIELDS = frozenset(
    {"type", "event_id", "turn_index", "branch_id", "parent_branch_path"}
)
# Fork stability pairs each call event with its corresponding result event.
_OPEN_CALL_TYPES = {"tool_call", "subagent_call"}
_CLOSE_RESULT_TYPES = {
    "tool_call": "tool_result",
    "subagent_call": "subagent_result",
}


def _of_no_team(manifest: Any) -> Any:
    """A graph record without creators on other machines; those keep the original."""
    if not isinstance(manifest, dict):
        return manifest
    out = dict(manifest)
    for part, key in (
        ("creatures", "parent_elsewhere"),
        ("channels", "creator_elsewhere"),
    ):
        if isinstance(out.get(part), list):
            out[part] = [
                (
                    {k: v for k, v in one.items() if k != key}
                    if isinstance(one, dict)
                    else one
                )
                for one in out[part]
            ]
    return out


def meta_of_its_own(parent_meta: Mapping[str, Any]) -> dict[str, Any]:
    """The metadata that a copy of a session may keep once it is a session of its own."""
    return {
        key: _of_no_team(value) if key == MANIFEST_KEY else value
        for key, value in parent_meta.items()
        if key not in _PARENT_ONLY_META
    }


def _decode_key(key_bytes: bytes | str) -> str:
    if isinstance(key_bytes, bytes):
        return key_bytes.decode("utf-8", errors="replace")
    return key_bytes


def check_fork_stability(
    events_in_range: list[tuple[str, dict[str, Any]]],
    *,
    at_event_id: int,
    pending_job_ids: set[str] | None = None,
) -> None:
    """Raise :class:`ForkNotStableError` if the fork point is unsafe.

    Events must be in storage order and bounded by ``at_event_id``. A call
    without an in-range result is unsafe only when its identifier is still in
    ``pending_job_ids``; completed calls whose result lies after the fork point
    do not prevent forking.
    """
    pending = set(pending_job_ids or set())

    opened: dict[str, dict[str, Any]] = {}
    closed: set[str] = set()
    for _key, evt in events_in_range:
        etype = evt.get("type", "")
        if etype in _OPEN_CALL_TYPES:
            call_id = job_of(evt)
            if call_id:
                opened[call_id] = evt
        elif etype in _CLOSE_RESULT_TYPES.values():
            call_id = job_of(evt)
            if call_id:
                closed.add(call_id)

    unstable: list[str] = []
    for call_id in opened:
        if call_id in closed:
            continue
        if call_id in pending:
            unstable.append(call_id)

    if unstable:
        raise ForkNotStableError(
            "Fork would split in-flight job(s) that are still running: "
            + ", ".join(sorted(unstable))
            + ". Interrupt or wait for completion before forking."
        )


def _iter_keys(table: KVault) -> list[str]:
    """Return every key in a KVault decoded to str."""
    return [_decode_key(k) for k in scan_keys(table)]


def _copy_table(src: KVault, dst: KVault, keys: list[str] | None = None) -> int:
    """Copy selected rows from ``src`` to ``dst`` and return the count.

    ``keys=None`` copies the complete table.
    """
    return copy_rows(src, dst, keys, what="fork table row")


def _copy_events(
    source: SessionStoreLike, dest: SessionStoreLike, keys: list[str]
) -> None:
    """Copy the events ``keys``, a part of them with each commit."""
    for start in range(0, len(keys), READ_CHUNK):
        copy_rows(
            source.events, dest.events, keys[start : start + READ_CHUNK], what="event"
        )
        dest.events.flush_cache()


def _copy_runs(source: SessionStoreLike, dest: SessionStoreLike, moment: float) -> None:
    """Copy the runs of sub-agents that had begun at ``moment``."""
    keys = set(_iter_keys(source.subagents))
    for key, meta in source.subagent_metas(source.subagent_keys()).items():
        began = meta.get("started_at") if isinstance(meta, dict) else None
        if isinstance(began, (int, float)) and began > moment:
            keys = {one for one in keys if not one.startswith(f"{key.prefix}:")}
        elif line := line_of(meta):
            dest.run_lines.carry(source.run_lines, line, line)
    _copy_table(source.subagents, dest.subagents, keys=sorted(keys))


def _copy_branch_views(source: SessionStoreLike, dest: SessionStoreLike) -> None:
    """Project persisted selections onto the child's surviving user history."""
    for key in _iter_keys(source.state):
        if not key.endswith(":branch_view"):
            continue
        events = dest.get_event_fields(key.removesuffix(":branch_view"), _PLACE_FIELDS)
        pairs = {
            (event.get("turn_index"), event.get("branch_id"))
            for event in events
            if event.get("type") in ("user_message", "user_input")
        }
        try:
            requested = _coerce_branch_view(source.state[key])
            surviving = {t: b for t, b in requested.items() if (t, b) in pairs}
            selected = (
                resolve_branch_view_strict(events, surviving) if surviving else {}
            )
        except InvalidBranchViewError:
            continue
        if selected:
            dest.state[key] = {str(t): b for t, b in selected.items()}


def _build_lineage(
    parent_meta: dict[str, Any],
    parent_session_id: str,
    at_event_id: int,
    mutate: Callable[[dict[str, Any]], dict[str, Any]] | None,
    created_at: str,
    turn: int | None = None,
) -> dict[str, Any]:
    """Build the fork lineage record for the child's meta.

    Existing lineage entries retain their original keys so ancestry remains
    traversable.
    """
    existing = parent_meta.get("lineage")
    if isinstance(existing, dict):
        merged: dict[str, Any] = dict(existing)
    else:
        merged = {}

    if mutate is None:
        mutation_label: str | None = None
    else:
        mutation_label = getattr(mutate, "__name__", None) or "custom"

    fork_record = {
        "parent_session_id": parent_session_id,
        "parent_format_version": parent_meta.get("format_version", 2),
        "fork_point": at_event_id,
        "fork_turn": turn,
        "fork_mutation": mutation_label,
        "fork_created_at": created_at,
        "parent_path": parent_meta.get("__parent_path__"),
    }
    merged["fork"] = fork_record
    return merged


def _record_child_in_parent(
    parent_meta_table: KVault,
    child_session_id: str,
    child_path: str,
    at_event_id: int,
    created_at: str,
    turn: int | None = None,
) -> None:
    """Append a child record to the parent's ``forked_children`` meta list."""
    try:
        existing = parent_meta_table["forked_children"]
    except KeyError:
        existing = []
    if not isinstance(existing, list):
        existing = []
    existing.append(
        {
            "session_id": child_session_id,
            "path": child_path,
            "fork_point": at_event_id,
            "fork_turn": turn,
            "fork_created_at": created_at,
        }
    )
    parent_meta_table["forked_children"] = existing


def _parent_of(source: SessionStoreLike) -> SessionStoreLike:
    """The session a fork of ``source`` comes from, which may be read from a copy."""
    return source.original or source


def _tell_parent(
    parent: SessionStoreLike, source: SessionStoreLike, **child: Any
) -> None:
    """Record a child in the session it was made from, on the thread of that one."""
    if parent is source:
        _record_child_in_parent(parent.meta, **child)
    else:
        parent.submit(_record_child_in_parent, parent.meta, **child).result()


def _on_its_way(folder: str, names: list[str]) -> set[str]:
    """What of an artifact folder has not arrived in it yet."""
    return {name for name in names if is_incoming(name)}


def _collect_copy_range(
    source: SessionStoreLike, at_event_id: int, *, whole: bool = False
) -> tuple[list[tuple[str, dict[str, Any]]], dict[str, Any] | None]:
    """Return ordered events through the fork point and that point's event.

    Only the event of the fork point has its long texts. A pearl deleted later is gone
    from the fork too, for its files are. ``whole`` gives all events, for a file where
    the id alone does not say which were before.
    """
    source.events.flush_cache()
    in_range: list[tuple[str, dict[str, Any]]] = []
    fork_point: dict[str, Any] | None = None
    for key_bytes, evt in read_prefix(source.events, what="event during fork scan"):
        key = _decode_key(key_bytes)
        if not isinstance(evt, dict):
            continue
        eid = evt.get("event_id")
        if not isinstance(eid, int):
            continue
        if eid > at_event_id and not whole and not counts_everywhere(evt):
            continue
        in_range.append((key, light_event(evt)))
        if eid == at_event_id:
            fork_point = dict(evt)
    # Match replay ordering, using the storage key only as a stable tiebreaker.
    in_range.sort(key=lambda pair: (pair[1].get("event_id", 0), pair[0]))
    return in_range, fork_point


@dataclass
class _Place:
    """Where a session is cut: ``who`` by the id of the event, the others also by the time."""

    at_event_id: int
    who: str
    # When that is; None where no event says it, and all are cut by the id.
    moment: float | None
    # Whether other files were copied into this one: ids rise within a creature only.
    is_mixed: bool
    # The id before the first event of each agent that stays behind.
    ends: dict[str, int] = field(default_factory=dict)

    def split(self, events: list[tuple[str, dict[str, Any]]]) -> list[tuple[str, dict]]:
        """The events before the cut."""
        taken = []
        for key, event in events:
            agent = agent_of(key)
            if self._is_before(agent, event):
                taken.append((key, event))
            else:
                before = event["event_id"] - 1
                self.ends[agent] = min(self.ends.get(agent, before), before)
        return taken

    def _is_before(self, agent: str, event: dict[str, Any]) -> bool:
        if not self._is_by_time(agent) and event["event_id"] > self.at_event_id:
            return False
        if self.moment is None or (
            _creature_of(agent) == _creature_of(self.who)
            and not self._is_by_time(agent)
        ):
            return True
        return (event.get("ts") or 0.0) <= self.moment

    def _is_by_time(self, agent: str) -> bool:
        return self.is_mixed and agent != self.who and self.moment is not None

    def end_of(self, agent: str, last: int) -> int:
        """The last id that counts for ``agent``, where ``last`` is that of the file."""
        end = self.ends.get(agent, last)
        return end if self._is_by_time(agent) else min(end, self.at_event_id)


def _place_of(
    source: SessionStoreLike,
    events: list[tuple[str, dict[str, Any]]],
    at_event_id: int,
    moment: float | None,
) -> _Place:
    who = ""
    if moment is None:
        keys = (key for key, one in events if one["event_id"] == at_event_id)
        if who := agent_of(next(keys, "")):
            moment = moment_of(events, at_event_id)
    return _Place(at_event_id, who, moment, _is_mixed(source))


def _creature_of(agent: str) -> str:
    """The creature whose log or whose attached agent's log this is."""
    return agent.partition(":attached:")[0]


def _is_mixed(source: SessionStoreLike) -> bool:
    return bool(source.meta.get("merged_at") or source.meta.get("split_at"))


def new_child_id(parent_session_id: str) -> str:
    """Build a child session identifier from its parent and a short UUID."""
    short = uuid.uuid4().hex[:8]
    return f"{parent_session_id}-fork-{short}"


def _fill_child(
    source: SessionStoreLike,
    dest: SessionStoreLike,
    in_range: list[tuple[str, dict[str, Any]]],
    parent_meta: dict[str, Any],
    *,
    child_session_id: str,
    taken: list[tuple[str, dict[str, Any]]],
    at: _Place,
    fork_point_event: dict[str, Any] | None,
    mutate: Callable[[dict[str, Any]], dict[str, Any]] | None,
    created_at: str,
    name: str | None,
) -> None:
    """Write everything that the child has beside its artifacts."""
    dest.meta["format_version"] = FORMAT_VERSION
    at_event_id = at.at_event_id
    cut = Cut(source, taken)
    moment = moment_of(taken, at_event_id) if at.moment is None else at.moment
    cut_at = at_event_id if at.who else None
    then = team_then(source, moment, _creature_of(at.who), cut_at)
    # Who had not done anything yet has its first event behind the cut as well.
    there = then.names if then.is_known else ()
    later = cut.latecomers().difference(there) | then.apart
    of_later = tuple(f"{agent}:" for agent in later)
    child_meta = dict(parent_meta)
    then.change_meta(child_meta)
    # The history of a bud begins with that of its original, whose team may be another.
    begun_with = source.with_originals(
        one for one in child_meta.get("agents") or () if one not in later
    )
    strange = _logs_of(then.apart.difference(begun_with))
    in_range = [one for one in in_range if not one[0].startswith(strange)]
    child_meta = meta_of_its_own(child_meta)
    # Child identity and lineage replace parent-local metadata after copying;
    # some records belong only to the parent.
    write_rows(
        dest.meta,
        list(meta_without(child_meta, later).items()),
        what="child meta key",
    )

    parent_session_id = str(parent_meta.get("session_id") or source.session_id)
    dest.meta["session_id"] = child_session_id
    dest.meta["conversation_id"] = new_conversation_id()
    dest.meta["created_at"] = created_at
    dest.meta["last_active"] = created_at
    dest.meta["status"] = "paused"
    if name is not None:
        dest.meta["name"] = name

    lineage = _build_lineage(
        parent_meta={**parent_meta, "__parent_path__": _parent_of(source).path},
        parent_session_id=parent_session_id,
        at_event_id=at_event_id,
        mutate=mutate,
        created_at=created_at,
        turn=(fork_point_event or {}).get("turn_index"),
    )
    dest.meta["lineage"] = lineage

    # Only the fork-point event may be rewritten or dropped.
    mutated_fork_event: dict[str, Any] | None = None
    if mutate is not None and fork_point_event is not None:
        try:
            result = mutate(dict(fork_point_event))
        except Exception as exc:
            raise RuntimeError(f"Fork mutate callable raised: {exc}") from exc
        if result is None:
            mutated_fork_event = None
        elif isinstance(result, dict):
            mutated_fork_event = result
        else:
            raise TypeError(
                "mutate callable must return a dict or None; "
                f"got {type(result).__name__}"
            )

    fork_point_key: str | None = None
    if fork_point_event is not None:
        for key, evt in in_range:
            if evt.get("event_id") == at_event_id:
                fork_point_key = key
                break

    if any(is_by_others(evt) for _, evt in in_range):
        dest.note_pearls_by_others(True)
    if mutate is None or fork_point_event is None:
        _copy_events(source, dest, [key for key, _ in in_range])
    else:
        # Reinsert the fork point only when the mutator returns an event.
        keys = [key for key, _ in in_range if key != fork_point_key]
        _copy_events(source, dest, keys)
        if mutated_fork_event is not None and fork_point_key is not None:
            # Preserve replay-critical identity when the mutator omits it.
            payload = dict(mutated_fork_event)
            payload.setdefault("event_id", at_event_id)
            payload.setdefault("type", fork_point_event.get("type", "user_message"))
            dest.events[fork_point_key] = payload

    # Caches and event counters describe the parent's log; the child rebuilds
    # them from its truncated copy.
    state_keys = [
        k
        for k in _iter_keys(source.state)
        if not is_of_one_file(k)
        and not k.startswith(of_later)
        and cut.keeps_state(k)
        and not is_checkpoint_key(k)
        and not is_team_row(k)
        and not k.endswith(":branch_view")
        and not stays_when_forked(k)
        # What waits for its turn waits in the parent, and only that one runs, but for
        # channel messages that are read later: ``carry_later`` below. A call
        # that a yes lets run once runs there too.
        and not k.startswith((TYPED_PREFIX, MAIL_PREFIX, RUN_PREFIX))
        and not k.endswith(GRANTED)
    ]
    _copy_table(source.state, dest.state, keys=state_keys)
    mark_copied(dest.state, state_keys)
    write_rows(dest.state, list(then.rows.items()), what="step of a team")
    for agent in saved_agents(source):
        if agent in later:
            continue
        if notes := source.load_note_entries(agent):
            dest.save_state(agent, notes=entries_until(notes, moment))
        end = at.end_of(agent, source.global_max_event_id)
        # The event at the fork point may be another one now.
        through = end if mutate is None else min(end, at_event_id - 1)
        carry_rows(source, dest, agent, through)
        # Its requests begin like those of the parent, and find them cached.
        key = f"{agent}:{CACHE_KEY}"
        dest.state[key] = source.state.get(key) or parent_session_id
    cut.say_usage(dest)
    cut.begin_count(dest)
    cut.copy_channels(dest)
    _copy_runs(source, dest, moment if cut.behind else math.inf)
    _copy_table(source.jobs, dest.jobs)
    cut.copy_turn_rollups(dest)
    if source.joined and JOINED_KEY not in dest.meta:
        dest.record_joined(source.joined)

    dest.flush()

    # Counters must reflect the child's copied rows before further appends.
    dest._event_seq.clear()
    dest._channel_seq.clear()
    dest._subagent_runs.clear()
    dest._global_event_id = 0
    dest._restore_counters()
    for agent in (with_mail(source) | cut.behind) - later:
        carry_later(source, dest, agent, cut.left_behind(agent))
    _copy_branch_views(source, dest)
    were, maybe = left_unsaid(source, then, moment, cut.wrote, cut.behind)
    if were or maybe:
        add_file_note(dest, NOT_IN_BRANCH, were=were, maybe=maybe)
        lineage["fork"]["missing"] = [*were, *maybe]
        dest.meta["lineage"] = lineage
    dest.flush()


def _logs_of(agents: Collection[str]) -> tuple[str, ...]:
    """What the keys of the events of ``agents``, and of who is attached to them, begin
    with."""
    return tuple(f"{agent}:{of}" for agent in agents for of in ("e", "attached:"))


def perform_fork(
    source: SessionStoreLike,
    target_path: str,
    *,
    at_event_id: int,
    mutate: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    name: str | None = None,
    pending_job_ids: set[str] | None = None,
    may_be_empty: bool = False,
    moment: float | None = None,
) -> SessionStoreLike:
    """Fork a session through one event, optionally rewriting that event.

    The child receives independent metadata, events, state, artifacts, and
    lineage, and the saved conversations up to the fork point, without any Drive
    commitment. It has its name once it is complete. With ``may_be_empty`` 0 stands for
    the place before the first event.

    The child has the team that there was at the cut. ``moment`` is the time of the cut
    where the event does not say it: that of another part of the team, or infinity for
    the team as it is now.

    A ``source`` that is a copy of an open store stands for its original.
    """
    parent = _parent_of(source)
    if at_event_id < (0 if may_be_empty else 1):
        raise ValueError(
            f"at_event_id must be >= 1 (event_ids start at 1, got {at_event_id})"
        )

    source.flush()
    events, fork_point_event = _collect_copy_range(
        source, at_event_id, whole=_is_mixed(source)
    )
    at = _place_of(source, events, at_event_id, moment)
    taken = at.split(events)
    keys = {key for key, _event in taken}
    in_range = [one for one in events if one[0] in keys or counts_everywhere(one[1])]
    if not in_range and not may_be_empty:
        raise ValueError(
            f"No events found with event_id <= {at_event_id}; refusing to fork"
        )
    fork_turn = (fork_point_event or {}).get("turn_index")

    check_fork_stability(
        in_range,
        at_event_id=at_event_id,
        pending_job_ids=pending_job_ids,
    )

    target = Path(target_path)
    if target.exists():
        raise FileExistsError(target)

    created_at = datetime.now(timezone.utc).isoformat()
    parent_meta: dict[str, Any] = {
        _decode_key(key): value
        for key, value in read_prefix(source.meta, what="parent meta key")
    }
    parent_session_id = str(parent_meta.get("session_id") or source.session_id)
    child_session_id = new_child_id(parent_session_id)
    child_name = name or child_session_id

    discard_abandoned(target, held=False)
    building = building_name(target)
    with ExitStack() as cleanup:
        cleanup.callback(discard, building)
        dest = type(source)(str(building))
        try:
            _fill_child(
                source,
                dest,
                in_range,
                parent_meta,
                child_session_id=child_session_id,
                fork_point_event=fork_point_event,
                mutate=mutate,
                created_at=created_at,
                name=name,
                taken=taken,
                at=at,
            )
        finally:
            dest.close(update_status=False)
        fold_in(building)
        copy_artifacts(
            Path(parent.path),
            target,
            Path(f"{building}.artifacts"),
            leave_out=_on_its_way,
        )
        if target.exists():
            raise FileExistsError(target)
        place(building, target)
    goes_on_as(parent.path, target)

    # A file of an older format belongs to the KT that wrote it; the child names it.
    version = parent_meta.get("format_version", FORMAT_VERSION)
    if version == FORMAT_VERSION and not parent.read_only:
        try:
            _tell_parent(
                parent,
                source,
                child_session_id=child_session_id,
                child_path=str(target),
                at_event_id=at_event_id,
                created_at=created_at,
                turn=fork_turn,
            )
        except Exception as e:
            logger.warning(
                "Fork could not update parent forked_children",
                parent_path=parent.path,
                error=str(e),
            )

    logger.info(
        "Session forked",
        parent_path=parent.path,
        child_path=str(target),
        fork_point=at_event_id,
        mutation=getattr(mutate, "__name__", None) if mutate else None,
        child_name=child_name,
    )

    return type(source)(str(target))
