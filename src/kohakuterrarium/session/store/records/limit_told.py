"""The limit a creature last told the user of, so that it is told once over a restart.

``state["<agent>:limit_told"]`` = [whether it is its own, limit], empty since more was
allowed or somebody wrote. Both functions read and write the file (require blocking).
"""

from typing import Any

import kohakuterrarium.session.run_state as run_state

LIMIT_TOLD_KEY = ":limit_told"


def keep(store: Any, agent: str, told: tuple[Any, ...]) -> None:
    if not run_state.is_frozen(store):
        store.state[f"{agent}{LIMIT_TOLD_KEY}"] = list(told)


def read(store: Any, agent: str) -> tuple[Any, ...]:
    return tuple(store.state.get(f"{agent}{LIMIT_TOLD_KEY}") or ())


__all__ = ["LIMIT_TOLD_KEY", "keep", "read"]
