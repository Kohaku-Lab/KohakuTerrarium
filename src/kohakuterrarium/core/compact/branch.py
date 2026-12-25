"""Which recorded events and turns a summary stands for, and its checkpoint."""

from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import Future
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, NamedTuple

from kohakuterrarium.core.compact.splice import (
    is_real_user_message,
)
from kohakuterrarium.core.conversation.locator import is_summary_message
from kohakuterrarium.core.memory.compaction import NOTES_CHARS
from kohakuterrarium.errors import ConversationSealedError
from kohakuterrarium.session.store.events.digest import job_of
from kohakuterrarium.session.store.records.conversation.snapshot import snapshot_tag
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _coerce_pairs(raw: Any) -> set[tuple[int, int]] | None:
    """Parse a persisted ``[[turn, branch], ...]`` list into a pair set."""
    if not isinstance(raw, (list, tuple)):
        return None
    pairs: set[tuple[int, int]] = set()
    for item in raw:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            try:
                pairs.add((int(item[0]), int(item[1])))
            except (TypeError, ValueError):
                continue
    return pairs or None


def _sorted_pairs(pairs: Sequence[tuple[int, int]] | set[tuple[int, int]]) -> list:
    return sorted([t, b] for (t, b) in pairs)


def compact_path_from_event(evt: Mapping[str, Any]) -> set[tuple[int, int]] | None:
    """Return the recorded branch lineage, or None for pathless legacy data."""
    return _coerce_pairs(evt.get("compact_path"))


def compact_source_path_from_event(
    evt: Mapping[str, Any],
) -> set[tuple[int, int]] | None:
    """Return the recorded input lineage, or None when absent."""
    raw = evt.get("compact_source_path")
    if not isinstance(raw, (list, tuple)) or not raw:
        return None
    pairs = set()
    for item in raw:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            return None
        turn, branch = item
        if type(turn) is not int or type(branch) is not int:
            return None
        if turn <= 0 or branch <= 0:
            return None
        pairs.add((turn, branch))
    return pairs


@dataclass(frozen=True)
class CompactRule:
    """A summary's replacement coverage and historical input dependencies."""

    replaced_from: int
    replaced_to: int
    path: set[tuple[int, int]] | None
    summary: str
    source_path: set[tuple[int, int]] | None
    source_recorded: bool = False
    result_event_ids: frozenset[int] = frozenset()
    notes_chars: int = 0

    def covers(self, event_id: object, turn_index: object, branch_id: object) -> bool:
        """Whether this replacement swallows one event of its own branch."""
        if not isinstance(event_id, int):
            return False
        if event_id in self.result_event_ids:
            return True
        if not self.replaced_from <= event_id <= self.replaced_to:
            return False
        if self.path is None:
            return True
        if not isinstance(turn_index, int) or not isinstance(branch_id, int):
            return False
        return (turn_index, branch_id) in self.path

    def inputs(self) -> set[tuple[int, int]] | None:
        """Return recorded dependencies, with the full path as a legacy fallback."""
        if self.source_recorded:
            return self.source_path
        return self.path

    def priority(self, selected_pairs: set[tuple[int, int]]) -> tuple[int, int]:
        """Rank summaries by how provable their reuse is for a selection."""
        if self.path is None:
            return (0, 0) if self.source_recorded else (1, 0)
        inputs = self.inputs() if self.inputs() is not None else self.path
        if inputs is None or not inputs.issubset(selected_pairs):
            return (0, 0)
        return (2, len(inputs))


def compact_rule_from_event(evt: Mapping[str, Any]) -> CompactRule | None:
    """Decode a persisted summary, without inferring missing dependencies."""
    if evt.get("type") not in ("compact_replace", "compact_complete"):
        return None
    replaced_from = evt.get("replaced_from_event_id")
    replaced_to = evt.get("replaced_to_event_id")
    if not isinstance(replaced_from, int) or not isinstance(replaced_to, int):
        return None
    summary = evt.get("summary") or evt.get("summary_text") or ""
    compact_round = evt.get("round")
    if (
        "compact_source_path" in evt
        and isinstance(compact_round, int)
        and compact_round > 0
    ):
        summary = (
            f"[Previous context summary (compact round {compact_round})]\n\n{summary}"
        )
    return CompactRule(
        replaced_from=replaced_from,
        replaced_to=replaced_to,
        path=compact_path_from_event(evt),
        summary=summary,
        source_path=compact_source_path_from_event(evt),
        source_recorded="compact_source_path" in evt,
        result_event_ids=frozenset(_result_ids(evt)),
        notes_chars=int(evt.get(NOTES_CHARS) or 0),
    )


def job_origin_pairs(events: list[dict]) -> dict[str, tuple[int, int]]:
    """Map internal tool identities to their issuing turns and branches."""
    origins: dict[str, tuple[int, int]] = {}
    for evt in events:
        if evt.get("type") not in ("tool_call", "subagent_call"):
            continue
        identity = job_of(evt)
        turn = evt.get("turn_index")
        branch = evt.get("branch_id")
        if not identity or not isinstance(turn, int) or not isinstance(branch, int):
            continue
        if turn > 0 and branch > 0:
            origins.setdefault(identity, (turn, branch))
    return origins


def _message_metadata(msg: Any) -> dict:
    metadata = getattr(msg, "metadata", None)
    return metadata if isinstance(metadata, dict) else {}


def _user_message_pairs(
    metadata: dict, origins: Mapping[str, tuple[int, int]] | None
) -> set[tuple[int, int]] | None:
    """Pairs one user message's text depends on, or ``None`` if unknown."""
    turn = metadata.get("turn_index")
    branch = metadata.get("branch_id")
    if not isinstance(turn, int) or not isinstance(branch, int):
        return None
    if turn <= 0 or branch <= 0:
        return None
    # A batch carrying job results without naming them proves no origin.
    if metadata.get("origin_known") is False:
        return None
    pairs = {(turn, branch)}
    for job_id in metadata.get("job_ids") or ():
        origin = (origins or {}).get(str(job_id))
        if origin is None:
            return None
        pairs.add(origin)
    return pairs


def summary_source_path(
    messages: Sequence[Any],
    *,
    origins: Mapping[str, tuple[int, int]] | None = None,
) -> set[tuple[int, int]] | None:
    """Collect dependencies of captured messages and their consumed summaries."""
    deps: set[tuple[int, int]] = set()
    open_turn: set[tuple[int, int]] | None = None
    for msg in messages:
        metadata = _message_metadata(msg)
        if is_summary_message(msg):
            if "compact_source_path" not in metadata:
                return None
            inherited = compact_source_path_from_event(metadata)
            if inherited is None:
                return None
            deps |= inherited
            continue
        role = getattr(msg, "role", None)
        if role == "user":
            pairs = _user_message_pairs(metadata, origins)
            if pairs is None:
                return None
            if metadata.get("kind") != "tool_results":
                open_turn = pairs
            deps |= pairs
            continue
        job_id = metadata.get("job_id")
        if job_id:
            origin = (origins or {}).get(str(job_id))
            if origin is None:
                return None
            deps.add(origin)
        # assistant / tool / folded feedback inherit the turn opened above.
        if open_turn is None:
            return None
        deps |= open_turn
    return deps or None


def _result_ids(metadata: Mapping[str, Any]) -> set[int]:
    raw = metadata.get("compact_result_event_ids")
    return (
        {value for value in raw if type(value) is int and value > 0}
        if isinstance(raw, (list, tuple))
        else set()
    )


def summary_result_event_ids(messages: Sequence[Any], events: list[dict]) -> set[int]:
    """Collect the identities of final results consumed by captured messages."""
    previous = [None, *events[:-1]] if events else []
    return _consumed_result_ids(messages, zip(events, previous))


def _consumed_result_ids(
    messages: Sequence[Any], events: Iterable[tuple[dict, dict | None]]
) -> set[int]:
    """Result identities ``messages`` consumed, from ``(event, event before it)`` pairs."""
    results: dict[str, set[int]] = {}
    for event, before in events:
        if event.get("type") not in ("tool_result", "subagent_result"):
            continue
        if type(event.get("event_id")) is not int:
            continue
        if before is not None and {
            k: v for k, v in event.items() if k not in {"event_id", "ts"}
        } == {k: v for k, v in before.items() if k not in {"event_id", "ts"}}:
            continue
        job_id = job_of(event)
        if job_id:
            results.setdefault(job_id, set()).add(event["event_id"])
    known_ids = set().union(*results.values()) if results else set()
    consumed: set[int] = set()
    for message in messages:
        metadata = _message_metadata(message)
        if is_summary_message(message):
            consumed.update(_result_ids(metadata))
            continue
        if metadata.get("tool_result_phase") == "pending":
            continue
        if getattr(message, "role", None) == "tool":
            event_id = metadata.get("result_event_id")
            if event_id in known_ids:
                consumed.add(event_id)
                continue
            job_ids = [metadata.get("job_id")]
        elif (
            metadata.get("kind") == "tool_results"
            and metadata.get("tool_result_phase") == "final"
        ):
            job_ids = metadata.get("job_ids") or []
        else:
            continue
        for job_id in job_ids:
            identities = results.get(str(job_id), set())
            if len(identities) == 1:
                consumed.update(identities)
    return consumed


async def capture_compact_metadata(
    store: Any,
    agent_name: str,
    agent: Any,
    messages: Sequence[Any],
    keep_count: int,
    compact_round: int,
    newest: int | None = None,
) -> dict:
    """Which events a summary of ``messages`` stands for, and what it is made from.

    ``messages`` are detached copies: they are read on the store's thread.
    ``newest`` is the last turn that ``keep_count`` counts; one that began since
    is not among those kept. An explicit null denotes unknown inputs.
    """
    path = current_path(agent)
    metadata = {
        "round": compact_round,
        "messages_compacted": len(messages),
        "turn_index": getattr(agent, "_turn_index", None),
        "branch_id": getattr(agent, "_branch_id", None),
        "parent_branch_path": list(getattr(agent, "_parent_branch_path", None) or []),
    }
    if path:
        metadata["compact_path"] = _sorted_pairs(path)
    inputs = _CompactInputs(None, {}, set())
    if store is not None:
        until = {pair for pair in path if newest is None or pair[0] <= newest}
        inputs = await store.run(
            _read_compact_inputs, store, agent_name, until, messages, keep_count
        )
    if inputs.replaced is not None:
        metadata["replaced_from_event_id"] = inputs.replaced[0]
        metadata["replaced_to_event_id"] = inputs.replaced[1]
    source_path = summary_source_path(messages, origins=inputs.origins)
    metadata["compact_source_path"] = (
        _sorted_pairs(source_path) if source_path else None
    )
    metadata["compact_result_event_ids"] = sorted(inputs.result_event_ids)
    return metadata


class _CompactInputs(NamedTuple):
    """What the event log contributes to one compaction's metadata."""

    replaced: tuple[int, int] | None
    origins: dict[str, tuple[int, int]]
    result_event_ids: set[int]


def _read_compact_inputs(
    store: Any,
    agent_name: str,
    path: set[tuple[int, int]],
    messages: Sequence[Any],
    keep_count: int,
) -> _CompactInputs:
    """Read a compaction's inputs, through the event digest when it can answer."""
    indexed = _indexed_compact_inputs(store, agent_name, path, messages, keep_count)
    if indexed is not None:
        return indexed
    try:
        events = list(store.get_events(agent_name))
    except Exception:  # noqa: BLE001 - the context still has to become smaller
        logger.warning("Compact log read failed", agent=agent_name, exc_info=True)
        events = []
    return _CompactInputs(
        compute_replaced_range(events, keep_count, path) if events else None,
        job_origin_pairs(events),
        summary_result_event_ids(messages, events),
    )


def _indexed_compact_inputs(
    store: Any,
    agent_name: str,
    path: set[tuple[int, int]],
    messages: Sequence[Any],
    keep_count: int,
) -> _CompactInputs | None:
    """The same inputs from the digest and the few events ``messages`` name."""
    try:
        digest = store.event_digest(agent_name)
        jobs: set[str] = set()
        result_ids: set[int] = set()
        for message in messages:
            metadata = _message_metadata(message)
            jobs.update(str(job) for job in metadata.get("job_ids") or () if job)
            if metadata.get("job_id"):
                jobs.add(str(metadata["job_id"]))
            if type(metadata.get("result_event_id")) is int:
                result_ids.add(metadata["result_event_id"])
        with store.digest_lock:
            if not (digest.regular and digest.complete):
                return None
            replaced = digest.replaced_range(path, keep_count)
            call_seqs, result_seqs = digest.job_seqs(jobs, result_ids)
        calls = store.get_events_at_seqs(agent_name, call_seqs)
        results = store.get_events_with_previous(agent_name, result_seqs)
    except Exception:  # noqa: BLE001 - compaction falls back to the whole log
        logger.warning("Compact digest read failed", agent=agent_name, exc_info=True)
        return None
    return _CompactInputs(
        replaced,
        job_origin_pairs([calls[seq] for seq in sorted(calls)]),
        _consumed_result_ids(messages, results),
    )


def newest_turn(messages: Sequence[Any]) -> int | None:
    """The last turn that ``messages`` or their summary name, if they name any."""
    turns = []
    for msg in messages:
        metadata = _message_metadata(msg)
        turns.append(metadata.get("turn_index"))
        turns += [turn for turn, _ in compact_source_path_from_event(metadata) or ()]
    return max((t for t in turns if type(t) is int and t > 0), default=None)


def live_turn_window(messages: Sequence[Any], boundary: int) -> int:
    """Count the turns that stay, with the one whose message is put back."""
    retained = sum(1 for msg in messages[boundary:] if is_real_user_message(msg))
    return retained + int(
        any(is_real_user_message(msg) for msg in messages[1:boundary])
    )


def current_path(agent: Any) -> set[tuple[int, int]]:
    """Return the agent's current historical lineage as turn/branch pairs."""
    if agent is None:
        return set()
    path: set[tuple[int, int]] = set()
    raw = getattr(agent, "_parent_branch_path", None)
    if raw:
        for item in raw:
            if not isinstance(item, (list, tuple)) or len(item) != 2:
                continue
            try:
                t, b = int(item[0]), int(item[1])
            except (TypeError, ValueError):
                continue
            if t > 0 and b > 0:
                path.add((t, b))
    ti = getattr(agent, "_turn_index", None)
    bi = getattr(agent, "_branch_id", None)
    if isinstance(ti, int) and isinstance(bi, int) and ti > 0 and bi > 0:
        path.add((ti, bi))
    return path


async def persist_compacted(
    store: Any,
    agent_name: str,
    agent: Any,
    conversation: Any,
    compact_count: int,
    last_compact_time: float,
) -> None:
    """Store a compacted conversation as the checkpoint of its branch.

    Its watermark covers every event queued before this call, written or not.
    Raises ``ConversationSealedError`` without writing when the conversation
    is sealed now or by the time the queued write runs.
    """
    conversation.check_writable()
    messages = deepcopy(conversation.snapshot_messages(preserve_pending_tail=True))
    branch = snapshot_tag(agent)

    def save(watermark: Future) -> None:
        conversation.check_writable()
        store.save_branch_snapshot(
            agent_name,
            messages,
            branch=branch,
            watermark=watermark.result(),
            compact_state={
                "compact_count": compact_count,
                "last_compact_time": last_compact_time,
            },
        )

    try:
        await store.run(save, store.submit(store.agent_max_event_id, agent_name))
    except ConversationSealedError:
        raise
    except Exception as e:
        logger.warning(
            "Failed to save compacted conversation", error=str(e), exc_info=True
        )


def compute_replaced_range(
    events: list[dict],
    keep_count: int,
    path: set[tuple[int, int]],
) -> tuple[int, int] | None:
    """Event id range a compaction covers, computed from the event log.

    Only events on the agent's current branch ``path`` are considered;
    the live zone keeps the last ``keep_count`` user turns of that path,
    so everything older is replaced by the summary.
    """
    if not path:
        return None
    # Deduplicate by turn so a duplicated user_message event (graph merge /
    # migration) cannot shift the "first live" turn and over-replace.
    user_turns: list[int] = []
    seen_turns: set[int] = set()
    for evt in events:
        if evt.get("type") != "user_message":
            continue
        ti = evt.get("turn_index")
        bi = evt.get("branch_id")
        if (
            isinstance(ti, int)
            and isinstance(bi, int)
            and (ti, bi) in path
            and ti not in seen_turns
        ):
            seen_turns.add(ti)
            user_turns.append(ti)
    if len(user_turns) <= keep_count:
        return None
    first_live = user_turns[-keep_count] if keep_count > 0 else None
    ids: list[int] = []
    for evt in events:
        eid = evt.get("event_id")
        ti = evt.get("turn_index")
        bi = evt.get("branch_id")
        if (
            not isinstance(eid, int)
            or not isinstance(ti, int)
            or not isinstance(bi, int)
        ):
            continue
        if (ti, bi) not in path:
            continue
        if first_live is not None and ti >= first_live:
            continue
        ids.append(eid)
    if not ids:
        return None
    return min(ids), max(ids)
