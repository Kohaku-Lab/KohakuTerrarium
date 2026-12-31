"""What a provider with a key of the GLM Coding Plan has left, and its reset cards."""

import asyncio
from typing import Any

from kohakuterrarium.llm.plan_windows import Window
from kohakuterrarium.llm.profiles.api_keys import NO_KEY, backend_api_key
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.studio.identity.glm.account import (
    GlmRefusedError,
    fetch_windows,
    list_cards,
    root_of,
    use_card,
)
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.env_interp import interpolate_env_vars
from kohakuterrarium.utils.logging import get_logger

httpx = deferred_module("httpx")

logger = get_logger(__name__)


def is_coding_plan(backend: LLMBackend) -> bool:
    """Whether ``backend`` is used at an address of the GLM Coding Plan."""
    return bool(_root(backend))


def _root(backend: LLMBackend) -> str:
    return root_of(interpolate_env_vars(backend.base_url or ""))


async def _account(backend: LLMBackend) -> tuple[str, str]:
    """The address and the key its account is asked with; the key may be empty."""
    key = await asyncio.to_thread(
        backend_api_key, backend.name, backend.api_key_env or ""
    )
    return _root(backend), "" if key == NO_KEY else key


async def get_windows(backend: LLMBackend) -> list[Window] | None:
    """The limits of the plan; None without a key or a plan."""
    root, key = await _account(backend)
    if not key:
        return None
    windows, _ = await fetch_windows(root, key)
    return windows or None


async def get_cards(backend: LLMBackend) -> list[dict[str, Any]]:
    """The reset cards of the plan, none when they cannot be told."""
    root, key = await _account(backend)
    if not key:
        return []
    try:
        cards = await list_cards(root, key)
    except (GlmRefusedError, httpx.HTTPError, ValueError) as error:
        logger.warning(
            "The reset cards could not be read", provider=backend.name, error=str(error)
        )
        return []
    return [card.to_dict() for card in cards]


async def consume_card(backend: LLMBackend, card_id: str) -> dict[str, str]:
    """Use up the card ``card_id``; what became of it as ``outcome``.

    ``used``, ``gone`` when there is no such card (any more), ``refused`` with the
    ``message`` of the service, ``unavailable`` when it was not reached, or ``unknown``
    when it did not say whether the card is used.
    """
    root, key = await _account(backend)
    try:
        cards = await list_cards(root, key) if key else []
    except GlmRefusedError as error:
        return {"outcome": "refused", "message": str(error)}
    except (httpx.HTTPError, ValueError) as error:
        logger.warning("The reset cards could not be read", error=str(error))
        return {"outcome": "unavailable"}
    card = next((one for one in cards if one.id == card_id), None)
    if card is None:
        return {"outcome": "gone"}
    try:
        await use_card(root, key, card)
    except GlmRefusedError as error:
        return {"outcome": "refused", "message": str(error)}
    except (httpx.ConnectError, httpx.ConnectTimeout) as error:
        logger.warning("The reset card was not used", error=str(error))
        return {"outcome": "unavailable"}
    except (httpx.HTTPError, ValueError) as error:
        logger.warning("Whether the reset card is used is unknown", error=str(error))
        return {"outcome": "unknown"}
    logger.info("Reset card used", provider=backend.name, card=card.kind)
    return {"outcome": "used"}


__all__ = ["consume_card", "get_cards", "get_windows", "is_coding_plan"]
