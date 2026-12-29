"""Session fork and branch handling.

Derives child paths, validates optional fork mutations, and drives
``SessionStore.fork`` without depending on HTTP schemas. Transport adapters
remain responsible for path resolution and response mapping.
"""

import asyncio
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import (
    ConflictError,
    InvalidRequestError,
    SessionError,
    SessionNotFoundError,
)
from kohakuterrarium.session.errors import ForkNotStableError
from kohakuterrarium.session.migrations import path_for_version
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.cut import Cut, moment_of as cut_at
from kohakuterrarium.session.store.lifecycle.open import (
    copied_beside,
    open_owned_store,
)
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.session.store.team.then import team_then
from kohakuterrarium.session.vault.io import key_text, read_prefix
from kohakuterrarium.studio.persistence.session_index.exchange import primary_agent
from kohakuterrarium.utils.deferred import deferred

light_event = deferred("kohakuterrarium.session.store.events.light:light_event")
# What tells of which turn an event is.
_TURN_FIELDS = frozenset({"event_id", "turn_index", "branch_id"})


def fork_target_path(parent: Path, fork_name: str) -> Path:
    """Return a versioned child path beside the parent session file."""
    base = parent.name.split(".kohakutr", 1)[0]
    child_bare = parent.parent / f"{base}-{fork_name}.kohakutr"
    return path_for_version(child_bare, FORMAT_VERSION)


def _drop_trailing(_evt: dict[str, Any]) -> None:
    return None


def _edit_user_message(content: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
    def mutate(evt: dict[str, Any]) -> dict[str, Any]:
        updated = dict(evt)
        updated["content"] = content
        return updated

    return mutate


def _inject_user_message(content: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
    def mutate(evt: dict[str, Any]) -> dict[str, Any]:
        updated = dict(evt)
        updated["_appended_user_message"] = content
        return updated

    return mutate


def _inject_tool_result(
    tool_call_id: str, output: str
) -> Callable[[dict[str, Any]], dict[str, Any]]:
    def mutate(evt: dict[str, Any]) -> dict[str, Any]:
        updated = dict(evt)
        injected = list(updated.get("_injected_tool_results") or [])
        injected.append({"call_id": tool_call_id, "output": output})
        updated["_injected_tool_results"] = injected
        return updated

    return mutate


def mutation_from_payload(
    kind: str,
    args: dict | None,
    fork_point_event: dict[str, Any],
) -> Callable[[dict[str, Any]], dict[str, Any] | None]:
    """Validate a mutation request and return its event mutator.

    Mutations that replace user messages or inject tool results require a
    compatible fork-point event type.
    """
    args = args or {}
    fork_type = fork_point_event.get("type", "")

    if kind == "drop_trailing":
        return _drop_trailing

    if kind == "edit_user_message":
        if fork_type != "user_message":
            raise InvalidRequestError(
                "edit_user_message requires the fork-point event to be "
                f"a user_message, got {fork_type!r}"
            )
        content = args.get("content")
        if not isinstance(content, str):
            raise InvalidRequestError("edit_user_message requires args.content: str")
        return _edit_user_message(content)

    if kind == "inject_user_message":
        content = args.get("content")
        if not isinstance(content, str):
            raise InvalidRequestError("inject_user_message requires args.content: str")
        return _inject_user_message(content)

    if kind == "inject_tool_result":
        if fork_type != "assistant_tool_calls":
            raise InvalidRequestError(
                "inject_tool_result requires the fork-point event to be "
                f"an assistant_tool_calls, got {fork_type!r}"
            )
        tool_call_id = args.get("tool_call_id")
        output = args.get("output")
        if not isinstance(tool_call_id, str) or not isinstance(output, str):
            raise InvalidRequestError(
                "inject_tool_result requires args.tool_call_id: str "
                "and args.output: str"
            )
        return _inject_tool_result(tool_call_id, output)

    raise InvalidRequestError(f"Unknown mutate.kind: {kind}")


def _numbered_events(store: SessionStore) -> Iterator[tuple[str, dict[str, Any]]]:
    """Every event that has an id, one after the other, as ``(key, event)``."""
    for key, event in read_prefix(store.events, what="event"):
        if isinstance(event, dict) and isinstance(event.get("event_id"), int):
            yield key_text(key), event


def find_fork_point(store: SessionStore, at_event_id: int) -> dict[str, Any] | None:
    """Return the event whose ``event_id == at_event_id``, or ``None``."""
    for _key, evt in _numbered_events(store):
        if evt.get("event_id") == at_event_id:
            return evt
    return None


def moment_of(store: SessionStore, at_event_id: int) -> float:
    """When a fork at this event is cut: at the end of a turn, or in the middle of one."""
    events = _numbered_events(store)
    return cut_at(((key, light_event(one)) for key, one in events), at_event_id)


def last_before(store: SessionStore, moment: float) -> int:
    """The id of the last event that happened until ``moment``, 0 for none."""
    return max(
        (
            event["event_id"]
            for _key, event in _numbered_events(store)
            if (event.get("ts") or 0.0) <= moment
        ),
        default=0,
    )


def is_nobody_there(store: SessionStore, at_event_id: int, moment: float) -> bool:
    """Whether the session had no creature at ``moment``, when this was its last event."""
    then = team_then(store, moment)
    if then.rows and not then.names:
        return True
    first = min((one["event_id"] for _, one in _numbered_events(store)), default=0)
    if first <= at_event_id:
        return False
    everybody = set(store.load_meta().get("agents") or ())
    return bool(everybody) and everybody <= Cut(store, ()).latecomers()


def end_of_turn(
    store: SessionStore, agent: str | None, turn: int, branch: int | None
) -> int:
    """The id of the last event of ``turn``, of its version ``branch`` when given."""
    agent = agent or primary_agent(store.load_meta())
    ends = [
        event["event_id"]
        for event in store.get_event_fields(agent, _TURN_FIELDS)
        if event.get("turn_index") == turn
        and branch in (None, event.get("branch_id"))
        and isinstance(event.get("event_id"), int)
    ]
    if not ends:
        raise InvalidRequestError(f"No turn {turn} of {agent!r} in this session")
    return max(ends)


def _fork_into_child(
    store: SessionStore,
    target_path: str,
    *,
    at_event_id: int,
    mutate: Callable[[dict], dict | None] | None,
    name: str | None,
    may_be_empty: bool,
    moment: float | None,
) -> dict[str, Any]:
    """Fork into a child store and close it on the calling thread; what was made.

    The child's complete SQLite lifecycle stays inside one dispatched call so
    creation, copy, and close all run on the affinity thread of ``store``.
    """
    child = store.fork(
        target_path,
        at_event_id=at_event_id,
        mutate=mutate,
        name=name,
        may_be_empty=may_be_empty,
        moment=moment,
    )
    try:
        fork = child.load_meta()["lineage"]["fork"]
        return {
            "session_id": child.session_id,
            "path": child.path,
            "missing": fork.get("missing") or [],
        }
    finally:
        child.close(update_status=False)


@asynccontextmanager
async def _to_read(
    path: Path, store: SessionStore | None
) -> AsyncIterator[SessionStore]:
    """The session at ``path`` to read all of; ``store`` when it runs, which goes on."""
    if store is not None:
        async with copied_beside(store) as copy:
            yield copy
        return
    owned = await open_owned_store(SessionStore.open_to_read, path)
    try:
        yield owned
    finally:
        # Never dispatched through ``run``: close shuts down the affinity executor
        # and cannot wait on itself.
        await asyncio.to_thread(owned.close, update_status=False)


async def fork_session_handler(
    session_path: Path,
    *,
    at_event_id: int | None = None,
    at_turn: int | None = None,
    agent: str | None = None,
    branch: int | None = None,
    mutate_kind: str | None = None,
    mutate_args: dict | None = None,
    name: str | None = None,
    store: SessionStore | None = None,
    may_be_empty: bool = False,
    moment: float | None = None,
) -> dict[str, Any]:
    """Fork a resolved session path and return transport-neutral metadata.

    It is cut at ``at_event_id``, or behind the turn ``at_turn`` of ``agent``. With
    ``may_be_empty`` 0 is the place before the first event. It has the team of that
    place, or of ``moment``; the answer names under ``missing`` who was in it and could
    not be brought back.

    A supplied live store remains caller-owned: the fork is made from a copy of its file,
    and the session goes on meanwhile. Missing paths are rejected before ``SessionStore``
    can create them. Invalid mutations raise ``InvalidRequestError``; target or
    stability conflicts raise ``ConflictError``; other failures are wrapped in
    ``SessionError``. Every blocking stage runs off the caller's event loop.
    """
    session_path = Path(session_path)
    if not session_path.exists():
        raise SessionNotFoundError(f"Session not found: {session_path}")
    if at_event_id is None and at_turn is None:
        raise InvalidRequestError("at_event_id or at_turn is needed")
    from_start = may_be_empty and at_event_id == 0
    if at_event_id is not None and at_event_id < 1 and not from_start:
        raise InvalidRequestError("at_event_id must be >= 1")

    try:
        async with _to_read(session_path, store) as source:
            if at_event_id is None:
                at_event_id = await source.run(
                    end_of_turn, source, agent, at_turn, branch
                )
            fork_point_event = await source.run(find_fork_point, source, at_event_id)
            if fork_point_event is None and not from_start:
                raise InvalidRequestError(
                    f"No event with event_id={at_event_id} in this session"
                )

            mutate: Callable[[dict], dict | None] | None = None
            if mutate_kind is not None:
                mutate = mutation_from_payload(
                    mutate_kind, mutate_args, fork_point_event
                )

            fork_name = name or f"fork-{uuid.uuid4().hex[:8]}"
            if any(char in fork_name for char in "/\\:"):
                raise InvalidRequestError(f"Invalid fork name: {fork_name!r}")
            target_path = fork_target_path(session_path, fork_name)
            if target_path.exists():
                raise ConflictError(f"Fork target already exists: {target_path.name}")

            try:
                made = await source.run(
                    _fork_into_child,
                    source,
                    str(target_path),
                    at_event_id=at_event_id,
                    mutate=mutate,
                    name=name,
                    may_be_empty=may_be_empty,
                    moment=moment,
                )
            except ForkNotStableError as exc:
                raise ConflictError(str(exc)) from exc
            except (ValueError, FileExistsError) as exc:
                raise InvalidRequestError(str(exc)) from exc
    except (InvalidRequestError, ConflictError, SessionNotFoundError):
        raise
    except Exception as exc:
        raise SessionError(f"Fork failed: {exc}") from exc

    return {**made, "fork_point": at_event_id}
