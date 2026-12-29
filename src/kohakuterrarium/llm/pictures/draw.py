"""Ask the chosen picture model, whichever format its service speaks."""

import asyncio
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.llm.codex.image.client import CodexImageClient
from kohakuterrarium.llm.grok.auth import XAI_HOST
from kohakuterrarium.llm.grok.image_gen import GrokImageClient
from kohakuterrarium.llm.pictures import gemini, images_api
from kohakuterrarium.llm.pictures.choice import PictureChoice
from kohakuterrarium.llm.pictures.models import CODEX, GEMINI, GROK, host_of
from kohakuterrarium.llm.pictures.order import (
    Drawn,
    PictureError,
    PictureOrder,
    Refuses,
    fitted,
)
from kohakuterrarium.llm.profiles.api_keys import usable_key
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.env_interp import interpolate_env_vars
from kohakuterrarium.utils.policies import host_switched_at

ask_with_keys = deferred("kohakuterrarium.llm.keys.using:ask_with_keys")

# How many requests run beside each other for a model that draws one picture each.
_AT_ONCE = 4


async def draw(
    choice: PictureChoice,
    order: PictureOrder,
    *,
    refuses: Refuses,
    endpoint: tuple[str, str] | None = None,
) -> tuple[list[Drawn], list[str]]:
    """What was drawn, by request, and what the user or the creature should know of it.

    ``endpoint`` is the address and the key of a creature's own Codex service.
    Raises :class:`PictureError` when nothing was drawn, ``ValueError`` for an order the
    model cannot take.
    """
    order, notes = fitted(order, choice.can, choice.name)
    if reason := refuses(_address(choice, endpoint)):
        reason += host_switched_at(reason)
        raise PictureError(f"SandboxViolation[network]: image_gen: {reason}")
    if order.count <= choice.can.many:
        return [await _one(choice, order, refuses, endpoint)], notes
    turn = asyncio.Semaphore(_AT_ONCE)

    async def next_one() -> Drawn:
        async with turn:
            return await _one(choice, replace(order, count=1), refuses, endpoint)

    got = await asyncio.gather(
        *(next_one() for _ in range(order.count)), return_exceptions=True
    )
    drawn = [one for one in got if isinstance(one, Drawn)]
    failed = [one for one in got if isinstance(one, BaseException)]
    if not drawn:
        raise failed[0]
    if failed:
        notes.append(f"{len(failed)} of {order.count} were not drawn: {failed[0]}")
    return drawn, notes


def _address(choice: PictureChoice, endpoint: tuple[str, str] | None) -> str:
    if choice.form == GROK:
        return f"https://{XAI_HOST}"
    if choice.form == CODEX:
        return _codex(choice, endpoint).base_url
    return interpolate_env_vars(choice.backend.base_url)


def _codex(
    choice: PictureChoice, endpoint: tuple[str, str] | None, key: str = ""
) -> CodexImageClient:
    if endpoint:
        return CodexImageClient(base_url=endpoint[0], api_key=endpoint[1])
    if not choice.backend.base_url:
        return CodexImageClient()
    base = interpolate_env_vars(choice.backend.base_url)
    return CodexImageClient(base_url=base, api_key=key or _key(choice))


def _key(choice: PictureChoice) -> str:
    backend = choice.backend
    key = usable_key(choice.provider, backend.api_key_env, backend.base_url)
    if not key:
        raise LLMNotConfiguredError(f"No key for {choice.provider} is there")
    return key


async def _one(
    choice: PictureChoice,
    order: PictureOrder,
    refuses: Refuses,
    endpoint: tuple[str, str] | None,
) -> Drawn:
    if choice.form == CODEX and (endpoint or not choice.backend.base_url):
        return await _by_codex(_codex(choice, endpoint), choice.model, order)
    if choice.form == GROK:
        return await _by_grok(choice.model, order)

    async def ask(key: str) -> Drawn:
        if choice.form == CODEX:
            return await _by_codex(_codex(choice, None, key), choice.model, order)
        given: dict[str, Any] = {
            "model": choice.model,
            "base_url": interpolate_env_vars(choice.backend.base_url),
            "key": key,
            "refuses": refuses,
        }
        if choice.form == GEMINI:
            return await gemini.draw(order, **given)
        manner = images_api.manner_of(host_of(choice.backend))
        return await images_api.draw(order, manner=manner, **given)

    env_var = choice.backend.api_key_env
    return await ask_with_keys(ask, _key(choice), choice.provider, env_var)


async def _by_codex(client: CodexImageClient, model: str, order: PictureOrder) -> Drawn:
    answer: dict[str, Any] = {}
    options: Mapping[str, Any] = {
        "model": model,
        "transparent_background": order.transparent,
        "gif": None if order.gif is None else dict(order.gif),
        "told": answer.update,
    }
    if order.images:
        parts = await client.edit(order.prompt, list(order.images), **options)
    else:
        parts = await client.generate(order.prompt, **options)
    return Drawn(parts, answer)


async def _by_grok(model: str, order: PictureOrder) -> Drawn:
    answer: dict[str, Any] = {}
    args = {
        "model": model,
        "prompt": order.prompt,
        "n": order.count,
        "aspect_ratio": order.ratio,
        "resolution": order.size.lower(),
        "quality": order.quality,
        "image_urls": order.images,
    }
    client = GrokImageClient()
    ask = client.edit if order.images else client.generate
    return Drawn(await ask(args, answer.update), answer)


__all__ = ["draw"]
