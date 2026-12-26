"""Record in a session what an embedding service counted for its searches."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.modules.plugin.usage import usage_row
from kohakuterrarium.session.machines.holder import is_of_worker
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

ROLE = "embedding"
TOKENS = "subagent_token_usage"


def record_tokens(store: Any, agent: str, embedder: Any) -> None:
    """Record the tokens ``embedder`` has used since the last time, for ``agent``.

    Models of this computer count none.
    """
    if agent and (row := _spent(embedder)):
        store.append_event(agent, TOKENS, row)


def _spent(embedder: Any) -> dict[str, Any] | None:
    """The row of what ``embedder`` has used and nobody recorded, which now counts as recorded."""
    if not (tokens := getattr(embedder, "unrecorded", 0)):
        return None
    embedder.unrecorded -= tokens
    asked = SimpleNamespace(
        provider_name=embedder.provider_name, model=embedder.model_name
    )
    row = usage_row(ROLE, {"prompt_tokens": tokens}, asked)
    return {"name": row.pop("subagent"), **row}


def record_tokens_in(path: str | Path, agent: str, embedder: Any) -> None:
    """:func:`record_tokens` for a saved session, or one that another store has open.

    Who writes to it gets the row then: the program that runs it, or the machine whose
    session it is a copy of.
    """
    if not agent or not (row := _spent(embedder)):
        return
    try:
        try:
            store = SessionStore(path, writer_lock=True, brief=True)
        except SessionLockedError:
            store = SessionStore(path)
        try:
            if store.holds_writer_lock and not is_of_worker(store.meta):
                store.take_left_events()
                store.append_event(agent, TOKENS, row)
            else:
                store.leave_event(agent, TOKENS, row)
        finally:
            store.close(update_status=False)
    except Exception as exc:  # noqa: BLE001 - the search has its answer
        logger.warning(
            "The tokens of a search are not recorded", path=str(path), error=str(exc)
        )


__all__ = ["record_tokens", "record_tokens_in"]
