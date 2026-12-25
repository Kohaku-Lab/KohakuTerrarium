"""What was said with a creature, as its session file tells it."""

from kohakuterrarium.session.conversation.continuation import load_persisted_branch_view
from kohakuterrarium.session.history.replay import replay_conversation
from kohakuterrarium.session.machines.holder import recorded_by_workers, workers_of
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.joined.names import is_fork_of_2_x
from kohakuterrarium.session.store.records.conversation.snapshot import saved_through

# The bulk of a log, of which a listing shows nothing.
_TOOL_WORK = frozenset({"tool_call", "tool_result"})


def said_with(store: SessionStore, agent: str) -> list[dict] | None:
    """The messages of ``agent``, also in a file without them.

    A machine saves the finished conversation in its own file only, and KT 2 made its
    forks without one. What this file lacks is replayed from the events, without what
    tools returned (blocking).
    """
    by_workers = bool(workers_of(store.meta))
    # Asked before the conversation is read: another machine may save a newer one now.
    behind = by_workers and _is_behind(store, agent)
    saved = store.load_conversation(agent)
    if saved is None:
        behind = by_workers or is_fork_of_2_x(store.meta.get)
    if not behind:
        return saved
    talk = [e for e in store.get_events(agent) if e.get("type") not in _TOOL_WORK]
    view = load_persisted_branch_view(store, agent)
    replayed = replay_conversation(talk, branch_view=view, include_metadata=True)
    return replayed or saved


def _is_behind(store: SessionStore, agent: str) -> bool:
    """Whether a worker recorded something after the conversation was saved here."""
    end = recorded_by_workers(store.meta, agent)
    if end is None:
        end = store.event_ends().get(agent, 0)
    last = store.get_events_at_seqs(agent, [end - 1]).get(end - 1) if end else None
    recorded = (last or {}).get("event_id")
    return (recorded or 0) > (saved_through(store, agent) or 0)


__all__ = ["said_with"]
