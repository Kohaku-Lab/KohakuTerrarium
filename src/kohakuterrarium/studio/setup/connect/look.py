"""Look at a saved provider without asking a model: address, key, models."""

import asyncio
from dataclasses import replace
from difflib import get_close_matches
from typing import Any

from kohakuterrarium.llm.discovery.cache import invalidate_discovery
from kohakuterrarium.llm.discovery.discovery import supports_discovery
from kohakuterrarium.llm.profiles.api_keys import NO_KEY, backend_api_key
from kohakuterrarium.llm.profiles.backends import is_builtin_backend, load_backends
from kohakuterrarium.llm.profiles.resolve import save_backend
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.studio.identity.api_keys import key_of_id, key_works
from kohakuterrarium.studio.setup.connect import address, check
from kohakuterrarium.studio.setup.connect.locate import locate
from kohakuterrarium.studio.setup.connect.request import Target
from kohakuterrarium.studio.setup.problems import SetupProblem, action, problem
from kohakuterrarium.studio.setup.texts import text

_NEAR = 3


async def look(
    name: str, model: str = "", lang: str = "en", *, key_id: str = ""
) -> dict[str, Any] | None:
    """What is right or wrong with the provider ``name``, and with its ``model``.

    ``key_id`` is the one of its keys to look with, else the one in use; a key that
    works is no longer passed over. Raises ``LookupError`` for a key that is not there.

    The answer has ``ok``, a ``title``, a ``cause``, the ``base_url`` and, for an
    unknown fault, the raw ``detail``; what the service answered is always there. An address that only lacks its ending is corrected and saved.
    None for a provider that has no address to look at.
    """
    backend = load_backends().get(name)
    if backend is None or not backend.base_url or not supports_discovery(backend):
        return None
    own = await asyncio.to_thread(key_of_id, name, key_id) if key_id else None
    try:
        target = _target(backend, own.secret if own is not None else "")
        found, models = await locate(target)
    except SetupProblem as failed:
        view = failed.problem.view(lang)
        return {
            "ok": False,
            "title": view["title"]["text"],
            "cause": view["cause"]["text"],
            "detail": _detail(view),
            "base_url": backend.base_url,
        }
    if own is not None:
        await asyncio.to_thread(key_works, name, own)
    cause = ""
    if found.base_url != target.base_url or found.base_url != backend.base_url:
        if not is_builtin_backend(backend) and "${" not in backend.base_url:
            save_backend(replace(backend, base_url=found.base_url))
            invalidate_discovery(name)
            cause = text("look.corrected", lang, address=found.base_url)
    ok, key, values = _models(models, model)
    title = text(key, lang, provider=check.named(found), **values)
    return {
        "ok": ok,
        "title": title,
        "cause": cause or (text("look.near", lang, **values) if not ok else ""),
        "detail": "",
        "base_url": found.base_url,
    }


def _detail(view: dict[str, Any]) -> str:
    if view["said"]:
        return view["said"]["text"]
    return view["detail"] if view["id"] == "unknown" else ""


def _target(backend: LLMBackend, key: str = "") -> Target:
    key = key or backend_api_key(backend.name, backend.api_key_env) or ""
    if backend.api_key_env and not key:
        raise problem("key_needed", action("edit_key"), provider=backend.name)
    api = "anthropic" if backend.backend_type == "anthropic" else "openai"
    places = (
        [backend.base_url]
        if is_builtin_backend(backend) or "${" in backend.base_url
        else address.places(backend.base_url, api)
    )
    first, *others = [
        Target(backend.name, place, replace(backend, base_url=place), key or NO_KEY)
        for place in places
    ]
    return replace(first, elsewhere=tuple(others))


def _models(models: list[Any] | None, wanted: str) -> tuple[bool, str, dict[str, Any]]:
    """Whether all is well, the text that says so, and what stands in it."""
    if models is None:
        return True, "look.no_list", {}
    ids = [model.id for model in models]
    if not wanted or wanted in ids or f"{wanted}:latest" in ids:
        return True, "look.ok", {"count": len(ids)}
    lower = {one.lower(): one for one in ids}
    near = get_close_matches(wanted.lower(), lower, _NEAR, 0.4) or list(lower)[:_NEAR]
    names = ", ".join(lower[one] for one in near)
    return False, "look.no_model", {"model": wanted, "models": names or "-"}


__all__ = ["look"]
