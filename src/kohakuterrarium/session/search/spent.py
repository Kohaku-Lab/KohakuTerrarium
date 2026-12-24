"""Record in a session what an embedding service counted for its searches."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from kohakuterrarium.modules.plugin.usage import usage_row
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

ROLE = "embedding"


def record_tokens(store: Any, agent: str, embedder: Any) -> None:
    """Record the tokens ``embedder`` has used since the last time, for ``agent``.

    Models of this computer count none.
    """
    tokens = getattr(embedder, "unrecorded", 0)
    if not tokens or not agent:
        return
    embedder.unrecorded -= tokens
    asked = SimpleNamespace(
        provider_name=embedder.provider_name, model=embedder.model_name
    )
    row = usage_row(ROLE, {"prompt_tokens": tokens}, asked)
    store.append_event(
        agent, "subagent_token_usage", {"name": row.pop("subagent"), **row}
    )


def record_tokens_in(path: str | Path, agent: str, embedder: Any) -> None:
    """:func:`record_tokens` for a session file that nobody has open for writing."""
    if not getattr(embedder, "unrecorded", 0):
        return
    try:
        store = SessionStore(path)
        try:
            record_tokens(store, agent, embedder)
        finally:
            store.close(update_status=False)
    except Exception as exc:  # noqa: BLE001 - the search has its answer
        logger.warning(
            "The tokens of a search are not recorded", path=str(path), error=str(exc)
        )


__all__ = ["record_tokens", "record_tokens_in"]
