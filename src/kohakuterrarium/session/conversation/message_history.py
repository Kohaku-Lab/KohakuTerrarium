"""Branch-aware history lookup helpers for agent message mutations."""

from collections.abc import Callable
from typing import Any, TypeVar

from kohakuterrarium.core.conversation.branch import build_branch_conversation
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.conversation.elide import (
    elide_stale_tool_results,
    estimate_tokens,
)
from kohakuterrarium.core.conversation.locator import (
    is_user_turn_message,
    user_message_indices_for_content,
    user_message_indices_for_turn,
)
from kohakuterrarium.core.known_files.record import read_known_files
from kohakuterrarium.session.conversation.replayed import replayed_compact_state
from kohakuterrarium.session.history.replay import (
    resolve_branch_view_strict,
    select_live_event_ids,
)
from kohakuterrarium.session.conversation.line import SavedLines
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.deferred import deferred

logger = get_logger(__name__)

lines_from_log = deferred(
    "kohakuterrarium.session.conversation.older.rows:lines_from_log"
)

_T = TypeVar("_T")


def resolve_edit_message_index(
    agent: Any,
    msgs: list[object],
    message_idx: int,
    *,
    turn_index: int | None = None,
    user_position: int | None = None,
    branch_view: dict[int, int] | None = None,
) -> int | None:
    """Resolve by turn metadata or exact unique legacy-content matching."""
    if turn_index is not None:
        metadata_matches = user_message_indices_for_turn(msgs, turn_index)
        if len(metadata_matches) == 1:
            return metadata_matches[0]
        if len(metadata_matches) > 1:
            logger.warning(
                "Ambiguous edit target metadata",
                turn_index=turn_index,
                matches=len(metadata_matches),
            )
            return None

        target_content = user_message_content_for_turn(
            agent,
            turn_index,
            branch_view=branch_view,
        )
        if target_content is not None:
            content_matches = user_message_indices_for_content(msgs, target_content)
            if len(content_matches) == 1:
                return content_matches[0]
            logger.warning(
                "Cannot uniquely match edit target content",
                turn_index=turn_index,
                matches=len(content_matches),
            )
            return None

        if user_position is None:
            return None
    if user_position is not None:
        if user_position < 0:
            return None
        seen = -1
        for idx, msg in enumerate(msgs):
            if not is_user_turn_message(msg):
                continue
            seen += 1
            if seen == user_position:
                return idx
        return None
    if message_idx < 0 or message_idx >= len(msgs):
        return None
    return message_idx


def live_user_turns(
    agent: Any,
    *,
    branch_view: dict[int, int] | None = None,
) -> list[int]:
    """Return live user turn indices in visible order."""
    if agent.session_store is None:
        return []
    indexed = _from_digest(
        agent.session_store,
        agent.config.name,
        lambda digest: digest.live_user_turns(branch_view) if digest.regular else None,
    )
    if indexed is not None:
        return indexed
    try:
        events = agent.session_store.get_events(agent.config.name)
    except Exception as exc:
        logger.warning(
            "Failed to read events for live turns",
            error=str(exc),
            exc_info=True,
        )
        return []
    live_ids = select_live_event_ids(events, branch_view=branch_view)
    seen_turns: set[int] = set()
    turns: list[tuple[int, int]] = []
    for event in events:
        if event.get("type") != "user_message":
            continue
        event_id = event.get("event_id")
        turn_index = event.get("turn_index")
        if not isinstance(event_id, int) or not isinstance(turn_index, int):
            continue
        if event_id not in live_ids or turn_index in seen_turns:
            continue
        seen_turns.add(turn_index)
        turns.append((turn_index, event_id))
    turns.sort(key=lambda pair: pair[0])
    return [turn_index for turn_index, _ in turns]


def turn_index_for_user_position(
    agent: Any,
    user_position: int,
    *,
    branch_view: dict[int, int] | None = None,
) -> int | None:
    """Return the live turn at one visible user-message position."""
    turns = live_user_turns(agent, branch_view=branch_view)
    if user_position < 0 or user_position >= len(turns):
        return None
    return turns[user_position]


def max_branch_id_for_turn(agent: Any, turn_index: int) -> int:
    """Return the largest persisted branch id for one turn."""
    if agent.session_store is None:
        return 0
    maximum = getattr(agent.session_store, "max_branch_id", None)
    if callable(maximum):
        try:
            return maximum(agent.config.name, turn_index)
        except Exception as exc:
            logger.warning(
                "Branch index unavailable; reading raw events",
                error=str(exc),
                exc_info=True,
            )
    try:
        events = agent.session_store.get_events(agent.config.name)
    except Exception as exc:
        logger.warning(
            "Failed to read events for branch lookup",
            error=str(exc),
            exc_info=True,
        )
        return 0
    max_branch = 0
    for event in events:
        if event.get("turn_index") != turn_index:
            continue
        branch_id = event.get("branch_id")
        if isinstance(branch_id, int) and branch_id > max_branch:
            max_branch = branch_id
    return max_branch


_UNANSWERED: Any = object()


def _from_digest(store: Any, agent_name: str, read: Callable[[Any], _T]) -> _T | None:
    """``read(digest)`` on the agent's event digest; ``None`` when it cannot answer."""
    digest_of = getattr(store, "event_digest", None)
    if not callable(digest_of):
        return None
    try:
        digest = digest_of(agent_name)
        with store.digest_lock:
            return read(digest) if digest.complete else None
    except Exception as exc:
        logger.warning("Event digest read failed", error=str(exc), exc_info=True)
        return None


def indexed_live_path(
    store: Any, agent_name: str, branch_view: dict[int, int]
) -> dict[int, int] | None:
    """``resolve_live_path`` of the agent's log, when its digest can answer."""
    outline = _from_digest(
        store,
        agent_name,
        lambda digest: digest.selection_events() if digest.regular else None,
    )
    if outline is None:
        return None
    last = max(branch_view, default=0)
    named = {
        turn: branch
        for turn, branch in resolve_branch_view_strict(outline, branch_view).items()
        if turn <= last
    }
    path = _from_digest(store, agent_name, lambda digest: digest.select(named))
    if path is None:
        return None
    return {turn: branch for turn, branch in path.items() if turn > 0 and branch > 0}


def _indexed_turn_content(
    store: Any, agent_name: str, turn_index: int, branch_view: dict[int, int] | None
) -> Any:
    """The turn's user content read through the event digest, when it can answer."""
    outline = _from_digest(store, agent_name, lambda digest: digest.selection_events())
    if outline is None:
        return _UNANSWERED
    target_branch = resolve_branch_view_strict(outline, branch_view).get(turn_index)
    if target_branch is None:
        return None
    try:
        found = store.user_message_events(agent_name, turn_index, target_branch)
    except Exception as exc:
        logger.warning("Turn-content read failed", error=str(exc), exc_info=True)
        return None
    return found[0].get("content") if found else None


def user_message_content_for_turn(
    agent: Any,
    turn_index: int,
    *,
    branch_view: dict[int, int] | None = None,
):
    """Return persisted user content from the selected branch of one turn."""
    if agent.session_store is None:
        return None
    indexed = _indexed_turn_content(
        agent.session_store, agent.config.name, turn_index, branch_view
    )
    if indexed is not _UNANSWERED:
        return indexed
    try:
        events = agent.session_store.get_events(agent.config.name)
    except Exception as exc:
        logger.warning(
            "Failed to read events for turn-content lookup",
            error=str(exc),
            exc_info=True,
        )
        return None
    selected = resolve_branch_view_strict(events, branch_view)
    target_branch = selected.get(turn_index)
    if target_branch is None:
        return None
    for event in events:
        if (
            event.get("type") == "user_message"
            and event.get("turn_index") == turn_index
            and event.get("branch_id") == target_branch
        ):
            return event.get("content")
    return None


def prepare_branch_view(
    agent: Any,
    branch_view: dict[int, int],
    *,
    events: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """The history of a selected subtree, for :func:`apply_prepared_branch_view`.

    ``events`` is the agent's log, for a caller that has read it.
    """
    if agent.session_store is None:
        raise RuntimeError("Cannot prepare a selected branch without a session store")
    if events is None:
        events = agent.session_store.get_events(agent.config.name)

    selected = resolve_branch_view_strict(events, branch_view)
    store, name = agent.session_store, agent.config.name
    if (line := SavedLines(store, name, events).on(selected)) is not None:
        return line
    lines = lines_from_log(store, name, events, selected)
    if (line := SavedLines(store, name, events, lines=lines).on(selected)) is not None:
        return line
    # Nothing was said on it.
    return {"messages": [], "selected": selected}


def apply_prepared_branch_view(
    agent: Any, prepared: dict[str, Any], *, candidate: Conversation | None = None
) -> None:
    """Install a prepared subtree onto the live agent."""
    messages = prepared["messages"]
    selected = prepared["selected"]
    conversation = agent.controller.conversation
    if candidate is None:
        candidate = build_branch_conversation(conversation, messages)
    agent._context_cutoff_event_id = prepared.get("context_cutoff_event_id", 0)
    manager = getattr(agent, "compact_manager", None)
    if manager is not None:
        state = prepared.get("compact_state") or replayed_compact_state(messages)
        manager._compact_count = state["compact_count"]
        manager._last_compact_time = state["last_compact_time"]
    if selected:
        max_turn = max(selected)
        agent._turn_index = max_turn
        agent._branch_id = selected[max_turn]
        agent._parent_branch_path = [
            (turn, branch)
            for turn, branch in sorted(selected.items())
            if 0 < turn < max_turn and branch > 0
        ]
    else:
        agent._turn_index = 0
        agent._branch_id = 0
        agent._parent_branch_path = []
    conversation.adopt_contents(candidate)

    controller = agent.controller
    config = getattr(controller, "config", None)
    if config is not None and getattr(config, "elide_tool_results", False):
        compact = getattr(agent, "compact_manager", None)
        starts_at = (
            compact.config.starts_at
            if compact is not None and compact.config.enabled
            else 0
        )
        if starts_at and estimate_tokens(conversation) >= starts_at:
            read_known_files(agent)
            elide_stale_tool_results(conversation)


def previous_branch_user_content(agent: Any):
    """Return user content from the nearest lower branch of the current turn."""
    if agent.session_store is None:
        return None
    try:
        events = agent.session_store.get_events(agent.config.name)
    except Exception as exc:
        logger.warning(
            "Failed to read events for prev-branch user",
            error=str(exc),
            exc_info=True,
        )
        return None
    latest_for_turn: dict | None = None
    latest_branch = -1
    for event in events:
        if (
            event.get("type") != "user_message"
            or event.get("turn_index") != agent._turn_index
        ):
            continue
        branch_id = event.get("branch_id")
        if not isinstance(branch_id, int):
            continue
        if branch_id < agent._branch_id and branch_id > latest_branch:
            latest_branch = branch_id
            latest_for_turn = event
    return latest_for_turn.get("content") if latest_for_turn is not None else None
