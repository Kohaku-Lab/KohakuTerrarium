"""What others than the user sent to a creature, on disk until its event log holds it.

``state["mail:<agent>"]`` = [{id, text, boot_id}]: the messages of creatures and
channels and the triggers that wait for a turn, as the model would read them. All
functions read and write the file (require blocking).
"""

from collections.abc import Collection
from typing import Any

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.core.slips.saved import told_in_slips
from kohakuterrarium.session.typed_inputs import logged_ids

MAIL_PREFIX = "mail:"
# In the meta of a slip: the messages it holds.
TOLD_MAIL = "mail"


def _read(store: Any, agent: str) -> list[dict[str, Any]]:
    return list(store.state.get(f"{MAIL_PREFIX}{agent}") or ())


def keep(store: Any, agent: str, waiting: dict[str, str]) -> None:
    """Hold ``waiting`` (id to text) as all that waits now; not while the server closes.

    What an earlier process left stays until :func:`settle`.
    """
    if run_state.is_frozen(store):
        return
    earlier = [
        one for one in _read(store, agent) if one["boot_id"] != run_state.BOOT_ID
    ]
    now = [
        {"id": mail_id, "text": text, "boot_id": run_state.BOOT_ID}
        for mail_id, text in waiting.items()
    ]
    with store.at_once():
        store.state[f"{MAIL_PREFIX}{agent}"] = [*earlier, *now]


async def until_kept(agent: Any) -> None:
    """Over when all that ``agent`` was sent so far is in its session file, if it has one."""
    store = getattr(agent, "session_store", None)
    if store is not None and not store.closed:
        await store.run(_after_all_before)


def _after_all_before() -> None:
    """The file is written in order: what was handed in before is there now."""


def left_unread(store: Any, agent: str) -> list[dict[str, Any]]:
    """What waited when the last process ended and no turn has taken."""
    waiting = _read(store, agent)
    if not waiting:
        return []
    told = logged_ids(store, agent) | told_in_slips(store, agent, TOLD_MAIL)
    return [one for one in waiting if one["id"] not in told]


def settle(store: Any, agent: str, ids: Collection[str]) -> None:
    """Forget what the creature was told of."""
    left = [one for one in _read(store, agent) if one["id"] not in ids]
    store.state[f"{MAIL_PREFIX}{agent}"] = left


__all__ = ["MAIL_PREFIX", "keep", "left_unread", "settle", "until_kept"]
