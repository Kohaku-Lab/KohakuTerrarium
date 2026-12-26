"""What a session has of the conversations of a creature, by branch."""

from types import SimpleNamespace
from typing import Any

from kohakuterrarium.session.conversation.message_history import prepare_branch_view
from kohakuterrarium.session.store.records.conversation.lines import LineRow


def conversation_on(
    store: Any, agent: str, view: dict[int, int]
) -> dict[str, Any] | None:
    """The conversation at the end of the branch ``view``, as a switch to it gives it.

    None when nothing was said on it.
    """
    config = SimpleNamespace(name=agent)
    found = prepare_branch_view(
        SimpleNamespace(session_store=store, config=config), view
    )
    return found if found["messages"] else None


def save_on(
    store: Any,
    agent: str,
    messages: list[dict],
    path: list[tuple[int, int]],
    *,
    compact: tuple[int, float] = (0, 0.0),
    cutoff: int = 0,
) -> int:
    """Save ``messages`` as what ``agent`` has on the branch ``path`` by now."""
    state = {"compact_count": compact[0], "last_compact_time": compact[1]}
    after = store.agent_max_event_id(agent)
    row = LineRow(0, messages, [list(pair) for pair in path], after, state, cutoff)
    return store.lines.add(agent, row)
