"""In which of its last turns a creature wrote in a channel, kept with the session.

``state["<agent>:channel_activity"]`` = {turns, wrote: {channel: turn}}. Both functions
read and write the file (require blocking).
"""

from typing import Any

import kohakuterrarium.session.run_state as run_state

ACTIVITY_KEY = ":channel_activity"


def keep(store: Any, agent: str, activity: dict[str, Any]) -> None:
    if not run_state.is_frozen(store):
        store.state[f"{agent}{ACTIVITY_KEY}"] = activity


def read(store: Any, agent: str) -> dict[str, Any] | None:
    return store.state.get(f"{agent}{ACTIVITY_KEY}")


__all__ = ["ACTIVITY_KEY", "keep", "read"]
