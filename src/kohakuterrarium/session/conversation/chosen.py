"""Which version of each turn a creature goes on with: chosen, saved and shown."""

from typing import Any

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

BRANCH_VIEW_STATE_SUFFIX = "branch_view"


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
