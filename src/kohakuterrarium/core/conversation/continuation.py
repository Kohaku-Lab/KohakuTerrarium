"""Continue a user turn on an explicitly selected persisted branch.

Idle text continuation reloads the in-memory conversation from the event
log when the requested view differs from the live path, then enqueues the
new user input. ``select_branch`` makes the same switch without new input.
Branch selection is persisted so resume restores it.
"""

from typing import Any

from kohakuterrarium.core.agent.history.message_history import (
    apply_prepared_branch_view,
    indexed_live_path,
    reload_conversation_under_branch_view,
)
from kohakuterrarium.core.conversation.branch import build_branch_conversation
from kohakuterrarium.core.jobs.job import running_jobs
from kohakuterrarium.errors import (
    AgentNotRunningError,
    ConflictError,
    HistoryMutationConflictError,
)
from kohakuterrarium.session.file_note import notes_at_their_turn
from kohakuterrarium.session.history.replay import (
    InvalidBranchViewError,
    recorded_branch_path,
    resolve_live_path,
    select_live_event_ids,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

BRANCH_VIEW_STATE_SUFFIX = "branch_view"

# What branch-view resolution reads from an event.
_BRANCH_FIELDS = frozenset(
    {"type", "event_id", "turn_index", "branch_id", "parent_branch_path"}
)


def branch_view_state_key(namespace: str) -> str:
    """Return the session-state key that stores the selected branch view."""
    return f"{namespace}:{BRANCH_VIEW_STATE_SUFFIX}"


def normalize_branch_view(value: Any) -> dict[int, int] | None:
    """Detach positive turn and branch coordinates supplied by a transport."""
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("branch_view must be a turn-to-branch mapping")
    result: dict[int, int] = {}
    for key, branch in value.items():
        if isinstance(key, str) and key.isascii() and key.isdecimal():
            key = int(key)
        if type(key) is not int or key <= 0 or type(branch) is not int or branch <= 0:
            raise ValueError("branch_view requires positive integer coordinates")
        if key in result:
            raise ValueError("branch_view contains duplicate turn coordinates")
        result[key] = branch
    return result


def encode_branch_view(view: dict[int, int] | None) -> dict[str, int] | None:
    """JSON-safe encoding of a selected branch view."""
    if not view:
        return None
    return {str(turn): branch for turn, branch in sorted(view.items())}


def load_persisted_branch_view(store: Any, namespace: str) -> dict[int, int] | None:
    """Read a previously persisted branch view, or None when absent."""
    if store is None:
        return None
    try:
        raw = store.state.get(branch_view_state_key(namespace))
    except Exception:
        return None
    if not raw:
        return None
    try:
        return normalize_branch_view(raw)
    except ValueError:
        return None


def persist_branch_view(
    store: Any, namespace: str, view: dict[int, int] | None
) -> None:
    """Write the selected view into session state, or drop it when empty."""
    if store is None:
        return
    key = branch_view_state_key(namespace)
    encoded = encode_branch_view(view)
    if encoded is None:
        store.state.pop(key, None)
    else:
        store.state[key] = encoded
    tell = getattr(store, "tell_choice", None)
    if tell is not None:
        tell()


def saved_branch_views(store: Any) -> dict[str, dict[str, int]]:
    """The view persisted for each creature of a session, for a copy of its log."""
    names = store.meta.get("agents") or ()
    return {
        name: raw
        for name in names
        if isinstance(raw := store.state.get(branch_view_state_key(name)), dict)
    }


def keep_branch_views(store: Any, views: Any) -> None:
    """Persist in a copy what :func:`saved_branch_views` told of the original."""
    if not isinstance(views, dict):
        return
    for name in {*views, *(store.meta.get("agents") or ())}:
        try:
            persist_branch_view(store, name, normalize_branch_view(views.get(name)))
        except ValueError:
            logger.warning("branch view of a copy is not valid", creature=name)


def live_branch_path(agent: Any) -> dict[int, int]:
    """Return the agent's current parent path plus the live turn/branch."""
    current: dict[int, int] = {}
    for pair in getattr(agent, "_parent_branch_path", ()) or ():
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            continue
        turn, branch = pair
        if type(turn) is int and turn > 0 and type(branch) is int and branch > 0:
            current[turn] = branch
    turn = getattr(agent, "_turn_index", 0)
    branch = getattr(agent, "_branch_id", 0)
    if type(turn) is int and turn > 0 and type(branch) is int and branch > 0:
        current[turn] = branch
    return current


def selected_branch_view(agent: Any) -> dict[int, int]:
    """The branch shown of each turn, for history / attach payloads."""
    store = getattr(agent, "session_store", None)
    namespace = getattr(getattr(agent, "config", None), "name", "") or ""
    persisted = load_persisted_branch_view(store, namespace)
    return _joined_view(persisted, live_branch_path(agent))


def _joined_view(
    persisted: dict[int, int] | None, live: dict[int, int]
) -> dict[int, int]:
    """``persisted`` with the later turns of ``live``, unless they are on another branch."""
    persisted = persisted or {}
    if any(live.get(turn, branch) != branch for turn, branch in persisted.items()):
        return persisted
    return persisted | live


def view_after_read(
    store: Any, namespace: str, before: dict[str, int] | None
) -> dict[str, int] | None:
    """The encoded view for events that were read since the view was ``before``.

    Rows of a branch that is not shown are written after the view that says so.
    """
    persisted = load_persisted_branch_view(store, namespace)
    return encode_branch_view(
        _joined_view(persisted, normalize_branch_view(before) or {})
    )


def selected_history(agent: Any, events: list[dict]) -> list[dict]:
    """Keep the events that a transcript of the agent's selected branches shows."""
    view = selected_branch_view(agent)
    live = select_live_event_ids(events, branch_view=view)
    shown = [
        event
        for event in events
        if not isinstance(event.get("event_id"), int) or event["event_id"] in live
    ]
    return notes_at_their_turn(shown, view)


def _history_mutation_in_flight(agent: Any) -> bool:
    mutation_lock = getattr(agent, "_message_mutation_lock", None)
    return mutation_lock is not None and mutation_lock.locked()


def compact_in_flight(agent: Any) -> bool:
    """Whether a compaction round currently owns the conversation."""
    manager = getattr(agent, "compact_manager", None)
    return manager is not None and bool(getattr(manager, "is_compacting", False))


def require_no_active_compact(agent: Any) -> None:
    """Reject history mutation while a compaction round can still splice it."""
    if compact_in_flight(agent):
        raise HistoryMutationConflictError(
            "Cannot change conversation history while compaction is running",
            code="compaction_running",
        )


def interruption_settlement_failed(agent: Any) -> bool:
    """Return whether an interrupted-job finalizer failed or remains pending."""
    finalizers = getattr(agent, "_interrupt_finalizers", ())
    return bool(finalizers) or bool(getattr(agent, "_interrupt_finalizer_error", None))


def require_no_running_jobs(agent: Any) -> None:
    """Reject history changes until running jobs and promoted handoffs settle."""
    if interruption_settlement_failed(agent):
        raise HistoryMutationConflictError(
            "Cannot continue a selected branch while interruption settlement is pending",
            code="interrupt_settling",
        )
    promoted = any(
        handle.promoted for handle in getattr(agent, "_active_handles", {}).values()
    )
    jobs = running_jobs(agent)
    if jobs or promoted:
        raise HistoryMutationConflictError(
            "Cannot continue a selected branch while a tool or background job is running",
            code="jobs_running",
            data={"jobs": _job_infos(agent, jobs)},
        )


def _job_infos(agent: Any, jobs: list[Any]) -> list[dict[str, Any]]:
    """JobInfo dicts for a jobs_running refusal (frontend decide prompt)."""
    job_info = getattr(agent, "_job_info", None)
    if callable(job_info):
        return [job_info(status.job_id) for status in jobs]
    return [
        {
            "job_id": status.job_id,
            "name": getattr(status, "type_name", None)
            or status.job_id.rsplit("_", 1)[0],
            "kind": "subagent" if status.job_id.startswith("agent_") else "tool",
            "turn_index": None,
        }
        for status in jobs
    ]


def _require_history_switch_available(agent: Any) -> None:
    if _history_mutation_in_flight(agent):
        raise HistoryMutationConflictError(
            "Cannot continue a selected branch while history is mutating",
            code="turn_active",
        )
    require_switch_admissible(agent)


def require_switch_admissible(
    agent: Any, *, tolerate_queued_input: bool = False
) -> None:
    """Refuse a branch switch for input unless the agent is idle and running."""
    agent._ensure_history_mutation_idle(tolerate_queued_input=tolerate_queued_input)
    if getattr(agent, "_running", True) is False:
        raise AgentNotRunningError(
            f"Agent {getattr(getattr(agent, 'config', None), 'name', '')!r} is not running — "
            "start() it before injecting input"
        )
    if getattr(agent, "_paused", False):
        raise HistoryMutationConflictError(
            "Cannot continue a selected branch while paused",
            code="paused",
        )
    require_no_running_jobs(agent)


async def _submit_event(agent: Any, event: Any, capture: Any) -> bool:
    if capture is None:
        return await agent._process_event(event)
    return await agent._process_event(event, capture=capture)


async def select_branch(
    agent: Any, turn_index: int | None = None, branch_id: int | None = None
) -> int:
    """Install and persist the path through one recorded branch.

    Without a target every turn returns to its latest branch. Later turns follow
    their latest compatible branch, except that reselecting a live branch keeps
    the live path. The caller must keep turns from starting meanwhile. Returns
    the number of non-system messages in the selected history.
    """
    store, namespace = agent.session_store, agent.config.name
    output = getattr(agent, "_session_output", None)
    if output is not None:
        await output.drain()
    current = live_branch_path(agent)

    def prepare() -> tuple[dict[str, Any], Any]:
        events = store.get_events(namespace)
        if turn_index is None or branch_id is None:
            view = {}
        elif current.get(turn_index) == branch_id:
            view = current
        else:
            view = recorded_branch_path(events, turn_index, branch_id)
        prepared = reload_conversation_under_branch_view(
            agent, resolve_live_path(events, view), events=events, apply=False
        )
        return prepared, build_branch_conversation(
            agent.controller.conversation, prepared["messages"]
        )

    prepared, candidate = await store.run(prepare)
    require_no_active_compact(agent)
    persist_branch_view(store, namespace, prepared["selected"])
    apply_prepared_branch_view(agent, prepared, candidate=candidate)
    return sum(message.role != "system" for message in candidate.get_messages())


def _requested_path(agent: Any, view: dict[int, int]) -> dict[int, int]:
    """The live path ``view`` asks for, from the event digest or the log's fields."""
    store, namespace = agent.session_store, agent.config.name
    try:
        path = indexed_live_path(store, namespace, view)
        if path is None:
            path = resolve_live_path(
                store.get_event_fields(namespace, _BRANCH_FIELDS), view
            )
    except InvalidBranchViewError as exc:
        raise ValueError(str(exc)) from exc
    return path


async def _continue_path(agent: Any, event: Any, view: dict[int, int]) -> None:
    """Make ``view`` the live history of ``agent`` when it is another one."""
    current = live_branch_path(agent)
    store, namespace = agent.session_store, agent.config.name
    if getattr(agent, "_running", True) is False or _history_mutation_in_flight(agent):
        _require_history_switch_available(agent)
    if view == current and load_persisted_branch_view(store, namespace) == current:
        return
    path = _requested_path(agent, view)
    if path == current:
        persist_branch_view(store, namespace, path)
        return
    _require_history_switch_available(agent)
    await agent._switch_to_branch(path)
    # Anything that arrived during the switch was sent after this event.
    if len(agent._event_inbox):
        event.context["insert_front"] = True


async def continue_on_branch(
    agent: Any, event: Any, view: dict[int, int], *, capture: Any = None
) -> bool:
    """Select a persisted subtree when needed, then enqueue the user event.

    An event sent while another one switches waits for that switch.
    """
    store = getattr(agent, "session_store", None)
    if store is None:
        current = live_branch_path(agent)
        if any(current.get(turn) != branch for turn, branch in view.items()):
            raise ConflictError(
                "Cannot continue a selected branch without a session store"
            )
        if _history_mutation_in_flight(agent):
            _require_history_switch_available(agent)
        return await _submit_event(agent, event, capture)
    async with agent._branch_send_lock:
        await _continue_path(agent, event, view)
    # Nothing may suspend between the switch and the event reaching the inbox.
    return await _submit_event(agent, event, capture)
