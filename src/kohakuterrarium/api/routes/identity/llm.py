"""Manage LLM backends, profiles, model defaults, and native-tool metadata."""

import asyncio
from typing import Any, Literal

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.deps import all_session_dirs
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import ConfigError, error_text
from kohakuterrarium.llm.discovery import words as discovery_words
from kohakuterrarium.llm.discovery.discovery import ModelDiscoveryError
from kohakuterrarium.llm.profiles.compaction.model import get_compact_model
from kohakuterrarium.llm.profiles.outage import save_outage
from kohakuterrarium.llm.profiles.resolve import PresetAlreadyExists
from kohakuterrarium.studio.identity.settings import config_paths
from kohakuterrarium.utils.deferred import deferred, deferred_module

config_words = deferred_module("kohakuterrarium.core.config.words")
look = deferred("kohakuterrarium.studio.setup.connect.look:look")
_LLM = "kohakuterrarium.studio.identity.llm"
choose_compact_model = deferred(f"{_LLM}.default:choose_compact_model")
get_backend = deferred(f"{_LLM}.backends:get_backend")
list_all_models_combined = deferred(f"{_LLM}.default:list_all_models_combined")
list_backend_types = deferred(f"{_LLM}.backends:list_backend_types")
list_backends = deferred(f"{_LLM}.backends:list_backends")
list_native_tools = deferred(f"{_LLM}.native_tools:list_native_tools")
list_profiles_payload = deferred(f"{_LLM}.profiles:list_profiles_payload")
model_price = deferred(f"{_LLM}.prices:model_price")
provider_models = deferred(f"{_LLM}.catalog:provider_models")
read_default = deferred(f"{_LLM}.default:read_default")
remove_backend = deferred(f"{_LLM}.backends:remove_backend")
remove_profile = deferred(f"{_LLM}.profiles:remove_profile")
resolve_and_set_default = deferred(f"{_LLM}.default:resolve_and_set_default")
save_backend_record = deferred(f"{_LLM}.backends:save_backend_record")
save_profile_record = deferred(f"{_LLM}.profiles:save_profile_record")
set_default = deferred(f"{_LLM}.default:set_default")

router = Router()


class OutageRequest(BaseModel):
    """``tries`` 0 has no end; ``first_wait`` is in seconds."""

    enabled: bool | None = None
    tries: int | None = None
    first_wait: float | None = None


class BackendRequest(BaseModel):
    """Describe a named LLM backend and its provider capabilities."""

    name: str
    backend_type: str = "openai"
    base_url: str = ""
    api_key_env: str | None = Field(
        default=None, description="Variable with the key; null keeps what is saved."
    )
    provider_name: str = ""
    provider_native_tools: list[str] = Field(default_factory=list)
    api_dialect: str | None = None
    parallel: bool | None = Field(
        default=None,
        description="Requests beside each other; null keeps what is saved.",
    )


class ProfileRequest(BaseModel):
    """Describe a model profile and its generation defaults."""

    name: str
    model: str
    provider: str = ""
    create_only: bool = False
    catalog_model_id: str | None = Field(
        default=None, description="Original model ID for a create-only discovery save."
    )
    max_context: int = 128000
    max_output: int = 16384
    context_window: int | None = None
    temperature: float | None = None
    reasoning_effort: str = ""
    service_tier: str = ""
    extra_body: dict | None = None
    provider_native_tools: list[str] | None = None
    api_dialect: str | None = None
    variation_groups: dict[str, dict[str, dict[str, Any]]] = Field(default_factory=dict)
    context_aliases: dict[str, int] = Field(default_factory=dict)
    background: bool | None = Field(
        default=None,
        description="A small model for work beside a creature; null keeps what is saved.",
    )
    takes: list[Literal["image", "audio", "video"]] | None = Field(
        default=None,
        description="What the model takes beside text; null: KT finds out. Left out, it "
        "keeps what is saved.",
    )

    price: dict[Literal["input", "output", "cached", "cache_write"], float] | None = (
        Field(
            default=None,
            description="US dollars for a million tokens; null: the price that KT knows. "
            "Left out, it keeps what is saved.",
        )
    )


class LookRequest(BaseModel):
    """What to look for at a provider: the id of a model, or nothing special.

    ``key_id`` is the one of its keys to look with; empty for the one in use.
    """

    model: str = ""
    key_id: str = Field("", max_length=64)


class DefaultModelRequest(BaseModel):
    """Select the profile used as the default model.

    ``name`` accepts ``provider/name`` or a bare preset name that resolves
    to exactly one preset; an empty string clears the default.
    """

    name: str


@router.get("/backends")
async def get_backends(paths: HostPaths = Depends(get_host_paths)):
    """Return all configured LLM backends, and the file they and the presets are in."""
    place = paths.shown(str(config_paths()["llm_profiles"]))
    return {"backends": list_backends(), "stored_in": place}


@router.post("/backends/{name}/models", dependencies=[Depends(verify_admin_token)])
async def discover_backend_models(
    name: str, refresh: bool = False, revalidate: bool = False, lang: str = "en"
):
    """Read the named host provider's catalog without saving presets.

    Catalogs are cached in-process; ``fetched_at`` is when the list was read
    upstream, and ``listed_by`` the program that made it, if one did, as in
    ``Claude Code 2.1.358``. ``stale`` is true when the data served is older than the cache
    TTL and a background refresh is in flight — it may be shown as-is
    meanwhile.

    ``refresh=true`` marks a user-initiated refresh: it waits for a fresh
    catalog and may recheck models.dev early (after one hour, never during
    backoff). ``revalidate=true`` is for automatic clients: it waits for a
    fresh catalog too but never triggers the manual registry recheck. ``lang`` is the
    language of the reason when there is no list.
    """
    try:
        return await provider_models(name, refresh=refresh, revalidate=revalidate)
    except ModelDiscoveryError as exc:
        raise HTTPException(exc.status, _said(str(exc), lang)) from None


def _said(reason: str, lang: str) -> str:
    """Why there is no model list, in ``lang`` where that is known."""
    return discovery_words.translated(reason, lang) or config_words.translated(
        reason, lang
    )


@router.post("/backends/{name}/look", dependencies=[Depends(verify_admin_token)])
async def look_at_backend(name: str, req: LookRequest, lang: str = "en"):
    """Say whether the address, the key and a model of a provider are right.

    Only the model list is read, no model is asked. ``look`` is null for a provider
    that has no address of its own.
    """
    if get_backend(name) is None:
        raise HTTPException(404, f"Provider not found: {name}")
    try:
        found = await look(name, req.model.strip(), lang, key_id=req.key_id)
    except LookupError as e:
        raise HTTPException(404, error_text(e)) from e
    return {"look": found}


@router.get("/backend-types")
async def get_backend_types():
    """Return every backend type a backend record may use."""
    return {"backend_types": list_backend_types()}


@router.post("/backends", dependencies=[Depends(verify_admin_token)])
async def create_backend(req: BackendRequest):
    """Validate and persist an LLM backend record."""
    try:
        await asyncio.to_thread(
            save_backend_record,
            name=req.name,
            backend_type=req.backend_type,
            base_url=req.base_url,
            api_key_env=req.api_key_env,
            provider_name=req.provider_name,
            provider_native_tools=list(req.provider_native_tools or []),
            parallel=req.parallel,
            **req.model_dump(include={"api_dialect"}, exclude_unset=True),
        )
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return {"status": "saved", "name": req.name}


@router.put("/backends/{name}/outage", dependencies=[Depends(verify_admin_token)])
async def put_outage(name: str, req: OutageRequest):
    """Change how a provider that does not answer is asked again.

    Fields that are left out stay; without any the default holds again.
    """
    if get_backend(name) is None:
        raise HTTPException(404, f"Provider not found: {name}")
    fields = req.model_dump(exclude_none=True) or None
    try:
        policy = await asyncio.to_thread(save_outage, name, fields)
    except ConfigError as e:
        raise HTTPException(400, str(e)) from e
    return {"name": name, "outage": policy.to_dict()}


@router.delete("/backends/{name}", dependencies=[Depends(verify_admin_token)])
async def delete_backend_route(name: str, presets: bool = False):
    """Delete a user's LLM backend, with ``presets`` its presets too.

    Answers with the presets deleted or left without a provider and with every
    setting that has no working model now.
    """
    try:
        deleted = await asyncio.to_thread(
            lambda: remove_backend(name, presets, session_dirs=all_session_dirs())
        )
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    if not deleted:
        raise HTTPException(404, f"Provider not found: {name}")
    return {"status": "deleted", "name": name, **deleted.to_dict()}


@router.get("/native-tools")
async def get_native_tools():
    """Return metadata for every provider-native built-in tool."""
    return {"tools": list_native_tools()}


@router.get("/profiles")
async def get_profiles():
    """Return all configured model profiles in API form."""
    return {"profiles": list_profiles_payload()}


@router.post("/profiles", dependencies=[Depends(verify_admin_token)])
async def create_profile(req: ProfileRequest):
    """Validate and persist a model profile for an existing provider."""
    try:
        await asyncio.to_thread(
            save_profile_record,
            create_only=req.create_only,
            catalog_model_id=req.catalog_model_id,
            name=req.name,
            model=req.model,
            provider=req.provider,
            max_context=req.max_context,
            max_output=req.max_output,
            context_window=req.context_window,
            temperature=req.temperature,
            reasoning_effort=req.reasoning_effort,
            service_tier=req.service_tier,
            extra_body=req.extra_body or {},
            provider_native_tools=req.provider_native_tools,
            variation_groups=req.variation_groups or {},
            context_aliases=req.context_aliases,
            background=req.background,
            **req.model_dump(
                include={"api_dialect", "takes", "price"}, exclude_unset=True
            ),
        )
    except PresetAlreadyExists as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as e:
        msg = str(e)
        if msg.startswith("Provider not found"):
            raise HTTPException(404, msg) from e
        raise HTTPException(400, msg) from e
    return {"status": "saved", "name": req.name, "provider": req.provider}


@router.delete(
    "/profiles/{provider}/{name}", dependencies=[Depends(verify_admin_token)]
)
async def delete_profile_route(provider: str, name: str):
    """Delete a provider-qualified model profile."""
    if not await asyncio.to_thread(remove_profile, name, provider):
        raise HTTPException(404, f"Profile not found: {provider}/{name}")
    return {"status": "deleted", "name": name, "provider": provider}


@router.get("/default-model")
async def get_default_model_route():
    """The default model with its options, and whether it has one that is unknown."""
    default, unknown = await asyncio.to_thread(read_default)
    return {"default_model": default, "unknown_option": unknown}


@router.post("/default-model", dependencies=[Depends(verify_admin_token)])
async def set_default_model_route(req: DefaultModelRequest):
    """Persist the default model, resolving the request to ``provider/name``.

    An empty name clears the default; anything else must resolve to exactly
    one preset, so a bare name shared by several providers is rejected
    instead of silently binding to the wrong one.
    """
    if not req.name:
        await asyncio.to_thread(set_default, "")
        return {"status": "set", "default_model": ""}
    identifier, error = await asyncio.to_thread(resolve_and_set_default, req.name)
    if error:
        if error.startswith("Preset not found"):
            raise HTTPException(404, error)
        raise HTTPException(400, error)
    return {"status": "set", "default_model": identifier}


@router.get("/compact-model")
async def get_compact_model_route():
    """Return the model for the compactions of every creature, empty for its own."""
    return {"compact_model": get_compact_model()}


@router.post("/compact-model", dependencies=[Depends(verify_admin_token)])
async def set_compact_model_route(req: DefaultModelRequest):
    """Choose the model for compactions; an empty name means the creature's own.

    Running creatures use it from their next compaction on.
    """
    identifier, error = await asyncio.to_thread(choose_compact_model, req.name)
    if error:
        raise HTTPException(404 if error.startswith("Preset not found") else 400, error)
    return {"status": "set", "compact_model": identifier}


@router.get("/models")
async def get_all_models_route():
    """Return the combined model catalog across configured backends."""
    return list_all_models_combined()


@router.get("/prices")
async def get_model_price(model: str):
    """What a million tokens of one model cost, and whether a subscription pays."""
    return model_price(model)
