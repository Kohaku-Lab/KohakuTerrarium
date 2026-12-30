"""The model list a provider itself reports, as rows a picker can show and save."""

import asyncio
from typing import Any

from kohakuterrarium.llm.discovery.cache import cached_discover_models
from kohakuterrarium.llm.discovery.discovery import listed_by
from kohakuterrarium.llm.presets.drafts import catalog_rows


async def provider_models(
    name: str, *, refresh: bool = False, revalidate: bool = False
) -> dict[str, Any]:
    """The rows of provider ``name``, when they were read, whether they are stale, and
    the program that named them, if one did.

    ``refresh`` is a person asking for a new list (it may recheck models.dev too);
    ``revalidate`` waits for a new list without that recheck. Raises
    ``ModelDiscoveryError`` when the provider gives none.
    """
    snapshot = await cached_discover_models(
        name, refresh=refresh or revalidate, registry_refresh=refresh
    )
    rows = await asyncio.to_thread(catalog_rows, name, list(snapshot.models))
    return {
        "models": rows,
        "fetched_at": snapshot.fetched_at_iso,
        "stale": snapshot.stale,
        "listed_by": listed_by(snapshot.models),
    }
