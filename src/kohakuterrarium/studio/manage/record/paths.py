"""The paths of sessions in what a manager saved of itself."""

from typing import Any

from kohakuterrarium.session.files import kept_path
from kohakuterrarium.utils.file.look import one_look


def with_kept_paths(state: Any) -> dict[str, Any]:
    """A saved state with every session under the one name KT has for it now (requires
    blocking); empty when ``state`` is none.

    An older KT, or one whose folder was reached another way, may have written another.
    """
    if not isinstance(state, dict):
        return {}
    state = dict(state)
    with one_look():
        if "session_path" in state:
            state["session_path"] = kept_path(state["session_path"] or "")
        for name in ("follows", "told_elsewhere"):
            if isinstance(state.get(name), dict):
                state[name] = {kept_path(p): one for p, one in state[name].items()}
        if isinstance(state.get("called_into"), list):
            state["called_into"] = [
                {**one, "path": kept_path(one.get("path") or "")}
                for one in state["called_into"]
            ]
    return state


__all__ = ["with_kept_paths"]
