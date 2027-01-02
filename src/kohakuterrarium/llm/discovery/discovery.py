"""On-demand model discovery for one configured backend, independent of chat."""

import asyncio
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium import __version__
from kohakuterrarium.llm.discovery import words as words
from kohakuterrarium.llm.discovery.endpoints import (
    catalog_kind,
    is_site_of,
    looks_like_bearer_endpoint,
)
from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.launcher.outside.told import way_of
from kohakuterrarium.llm.codex.auth import (
    LoginServiceError,
    valid_subscription_tokens,
)
from kohakuterrarium.llm.codex.effort import CODEX_CLIENT_MODES
from kohakuterrarium.llm.codex.image.budget import CODEX_BASE_URL
from kohakuterrarium.llm.endpoint import is_local_endpoint, is_near, listens
from kohakuterrarium.llm.grok.auth import GrokTokens
from kohakuterrarium.llm.grok.catalog import is_xai, plain_rows
from kohakuterrarium.llm.model_registry import (
    _BACKGROUND_TASKS,
    _swallow_task_error,
    load_index,
    lookup,
)
from kohakuterrarium.llm.presets.drafts import suggest_drafts
from kohakuterrarium.llm.profiles.efforts import REASONING_ORDER
from kohakuterrarium.llm.profiles.api_keys import backend_api_key
from kohakuterrarium.llm.profiles.backends import load_backends
from kohakuterrarium.llm.profiles.backend_registry import (
    load_backend_class,
    package_backend,
)
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.env_interp import interpolate_env_vars
from kohakuterrarium.utils.outside.clients import async_client
from kohakuterrarium.utils.outside.refused import unreached
from kohakuterrarium.utils.secrets import mask_keys

own_words = deferred("kohakuterrarium.llm.recovery.errors:own_words")
said_words = deferred("kohakuterrarium.llm.recovery.errors:said_words")
stated_refusal = deferred("kohakuterrarium.llm.recovery.refusal:stated_refusal")

httpx = deferred_module("httpx")


class ModelDiscoveryError(ValueError):
    """Why a model list was not read, in the sentences of ``discovery_words``.

    What the provider answered stands on a second line, without any key.
    """

    def __init__(self, message: str, status: int = 502, *, answered: str = ""):
        told = words.ANSWERED.format(said=answered)
        super().__init__(f"{message}\n{told}" if answered else message)
        self.status = status


class NothingAnswers(ModelDiscoveryError):
    """No server listens at an address on this computer or in its network."""

    def __init__(self) -> None:
        super().__init__(words.NOTHING_ANSWERS)


class _CatalogUnauthorized(ModelDiscoveryError):
    """Credential rejected. A subscription adapter may try its next login."""


@dataclass(frozen=True)
class DiscoveredModel:
    """Provider-reported metadata. Absent limits and capabilities stay unknown."""

    id: str
    name: str = ""
    max_context: int | None = None
    max_output: int | None = None
    input_modalities: tuple[str, ...] = ()
    output_modalities: tuple[str, ...] = ()
    reasoning_levels: tuple[str, ...] = ()
    # Package backends may suggest preset fields; see llm/presets/drafts.py.
    preset: dict | None = None
    # Field names whose final value came from the models.dev registry
    # rather than the endpoint; registry values still sit behind builtins.
    registry_fields: frozenset[str] = frozenset()
    # The endpoint's own default reasoning level, if it reported one.
    default_reasoning_level: str = ""
    # (mode, service_tier) speed options, e.g. ("fast", "priority").
    speed_tiers: tuple[tuple[str, str], ...] = ()
    # The program that named the model, with its version, when that decides the list.
    listed_by: str = ""


def listed_by(models: Iterable[DiscoveredModel]) -> str:
    """The programs that made a list of models, for whoever looks at it."""
    return ", ".join(sorted({one.listed_by for one in models if one.listed_by}))


def _catalog_kind(backend: LLMBackend, base_url: str) -> str:
    protocol = backend.backend_type
    if protocol == "grok-subscription" or (
        protocol == "codex" and not backend.base_url
    ):
        return protocol
    if protocol in {"openai", "anthropic", "codex"}:
        try:
            url = urlsplit(base_url or "")
            if (
                url.scheme not in {"https", "http"}
                or not url.hostname
                or url.username
                or url.query
                or url.fragment
            ):
                return ""
            url.port  # Validate an explicitly configured port.
        except ValueError:
            return ""
        if protocol == "anthropic":
            return "anthropic"
        endpoint = base_url.rstrip("/")
        if endpoint == "https://generativelanguage.googleapis.com/v1beta/openai":
            return "gemini"
        if endpoint == "https://openrouter.ai/api/v1":
            return "openrouter"
        if is_site_of(backend.name, endpoint):
            return backend.name
        return catalog_kind(endpoint) or "openai-compatible"
    descriptor = package_backend(backend.backend_type)
    return "package" if descriptor and descriptor.model_discovery else ""


def supports_discovery(backend: LLMBackend) -> bool:
    return bool(_catalog_kind(backend, interpolate_env_vars(backend.base_url)))


def _positive(value) -> int | None:
    return value if type(value) is int and value > 0 else None


def _strings(value) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(item.lower() for item in value if isinstance(item, str) and item)


def _object(value) -> dict:
    return value if isinstance(value, dict) else {}


# Where a request carries its key.
_KEYS = ("authorization", "x-api-key", "api-key", "x-goog-api-key")


def _without_keys(text: str, headers: Any) -> str:
    for name in _KEYS:
        if key := headers.get(name, "").removeprefix("Bearer "):
            text = text.replace(key, "***")
    return mask_keys(text)


def _refused(response: "httpx.Response", headers: Any) -> ModelDiscoveryError:
    """What a status that is no success means, with the words of the provider."""
    status = response.status_code
    body = _without_keys(response.text, headers)
    fault = Exception(body)
    try:
        fault.body = json.loads(body)
    except ValueError:
        fault.body = body
    answered = " · ".join(
        filter(None, (f"HTTP {status}" if status >= 300 else "", own_words(fault)))
    )
    kind, said = ModelDiscoveryError, words.REFUSED
    if status in {404, 405, 501}:
        said = words.NO_LIST
    elif status in {401, 403}:
        kind = _CatalogUnauthorized if status == 401 else ModelDiscoveryError
        said = words.NO_ACCESS
    elif status == 429 or status >= 500:
        said = words.LATER
    return kind(said, answered=answered)


def _unreadable(got: Any) -> ModelDiscoveryError:
    """``got`` is no model list."""
    text = got if isinstance(got, str) else json.dumps(got, ensure_ascii=False)
    return ModelDiscoveryError(
        words.UNREADABLE, answered=said_words(mask_keys(text)).strip()
    )


async def _get(client, url, **params) -> dict:
    try:
        response = await client.get(url, params=params)
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise _refused(exc.response, client.headers) from None
    except httpx.RequestError as exc:
        unread = ModelDiscoveryError(unreached(exc, url).plain())
        unread.way = way_of(exc)
        raise unread from None
    try:
        payload = response.json()
    except ValueError:
        raise _unreadable(response.text) from None
    if not isinstance(payload, dict):
        raise _unreadable(payload)
    if payload.get("success") is False:
        raise _refused(response, client.headers)
    return payload


def _rows(payload, key):
    rows = payload.get(key)
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise _unreadable(payload)
    return rows


def _model_id(row, key="id"):
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise _unreadable(row)
    return value


async def _qwen_models(client, base_url):
    endpoint = urlsplit(base_url)
    if endpoint.path != "/compatible-mode/v1" or endpoint.query or endpoint.fragment:
        raise ModelDiscoveryError(words.QWEN_ADDRESS)
    url = endpoint._replace(path="/api/v1/models").geturl()
    models = []
    received = 0
    previous_page = None
    for page in range(1, 201):
        data = await _get(
            client,
            url,
            providers="qwen",
            capabilities="TG",
            page_no=page,
            page_size=100,
        )
        result = _object(data.get("output"))
        rows = _rows(result, "models")
        total = result.get("total")
        if type(total) is not int or total < 0 or result.get("page_no", page) != page:
            raise _unreadable(result)
        ids = [_model_id(row, "model") for row in rows]
        if total and (not ids or ("page_no" not in result and ids == previous_page)):
            raise ModelDiscoveryError(words.INCOMPLETE)
        previous_page = ids
        received += len(rows)
        for row in rows:
            capabilities = row.get("capabilities", ["TG"])
            if not isinstance(capabilities, list):
                raise _unreadable(row)
            if row.get("provider", "qwen") != "qwen" or "TG" not in capabilities:
                continue
            info = _object(row.get("model_info"))
            modalities = _object(row.get("inference_metadata"))
            models.append(
                DiscoveredModel(
                    id=row["model"],
                    name=row.get("name") or row["model"],
                    max_context=_positive(info.get("context_window")),
                    max_output=_positive(info.get("max_output_tokens")),
                    input_modalities=_strings(modalities.get("request_modality")),
                    output_modalities=_strings(modalities.get("response_modality")),
                )
            )
        if received >= total:
            return models
    raise ModelDiscoveryError(words.INCOMPLETE)


def _reasoning_level(value) -> str:
    """A normalized reasoning level name, or "" when unusable."""
    if not isinstance(value, str):
        return ""
    level = value.strip().lower()
    return level if _LEVEL_NAME.fullmatch(level) else ""


_LEVEL_NAME = re.compile(r"[a-z0-9_-]+")


def _codex_level(value: Any) -> str:
    """A Codex catalog effort as a level; empty for a Codex client mode."""
    level = _reasoning_level(value)
    return "" if level in CODEX_CLIENT_MODES else level


# The catalog's context_window is the client's budget; the model's total
# window is the max_context_window ceiling plus this output reservation
# (872k + 128k = 1M = CODEX_CONTEXT_WINDOW).
_CODEX_OUTPUT_RESERVE = 128000


async def _fetch_catalog(client, kind, base_url):
    if kind in {"anthropic", "gemini"}:
        return await _paged_models(client, kind, base_url)
    if kind == "codex":
        # Version of the Codex catalog protocol this adapter understands.
        data = await _get(client, base_url + "/models", client_version="0.169.0")
        return [
            DiscoveredModel(
                id=_model_id(row, "slug"),
                name=row.get("display_name") or row["slug"],
                # The catalog's ``context_window`` is the Codex client's own
                # operating budget and is never used. The total window is
                # ``max_context_window`` plus the output reservation: the
                # 872k ceiling plus 128k output equals CODEX_CONTEXT_WINDOW.
                max_context=(
                    (
                        (_positive(row.get("max_context_window")) or 0)
                        + _CODEX_OUTPUT_RESERVE
                    )
                    if _positive(row.get("max_context_window"))
                    else None
                ),
                input_modalities=_strings(row.get("input_modalities")),
                reasoning_levels=tuple(
                    _codex_level(level.get("effort"))
                    for level in row.get("supported_reasoning_levels") or []
                    if isinstance(level, dict) and _codex_level(level.get("effort"))
                ),
                default_reasoning_level=_codex_level(
                    row.get("default_reasoning_level")
                ),
            )
            for row in _rows(data, "models")
            if row.get("visibility", "list") == "list"
        ]
    if kind == "openrouter":
        path = "/models/user" if "authorization" in client.headers else "/models"
        payload = await _get(client, base_url + path)
        models = []
        for row in _rows(payload, "data"):
            architecture = _object(row.get("architecture"))
            outputs = _strings(architecture.get("output_modalities"))
            if outputs and "text" not in outputs:
                continue
            models.append(
                DiscoveredModel(
                    id=_model_id(row),
                    name=row.get("name") or row["id"],
                    max_context=_positive(row.get("context_length")),
                    max_output=_positive(
                        _object(row.get("top_provider")).get("max_completion_tokens")
                    ),
                    input_modalities=_strings(architecture.get("input_modalities")),
                    output_modalities=outputs,
                    reasoning_levels=_openrouter_levels(row),
                    default_reasoning_level=_openrouter_default(row),
                )
            )
        return models
    if kind == "qwen":
        return await _qwen_models(client, base_url)
    if kind == "opencode-go":
        payload = await _get(client, "https://opencode.ai/inference/go/v1/models")
        models = []
        for row in _rows(payload, "data"):
            if row.get("type", "chat") != "chat":
                continue
            limits = _object(row.get("limit"))
            modalities = _object(row.get("modalities"))
            reasoning = _object(_object(row.get("capabilities")).get("reasoning"))
            models.append(
                DiscoveredModel(
                    id=_model_id(row),
                    name=row.get("name") or row["id"],
                    max_context=_positive(limits.get("context")),
                    max_output=_positive(limits.get("output")),
                    input_modalities=_strings(modalities.get("input")),
                    output_modalities=_strings(modalities.get("output")),
                    reasoning_levels=_strings(reasoning.get("effort")),
                )
            )
        return models
    payload = await _get(client, base_url + "/models")
    rows = _rows(payload, "data")
    if base_url == "https://api.openai.com/v1":
        # /models includes dedicated media, embedding and legacy completion APIs.
        rows = [row for row in rows if not _NON_CHAT_OPENAI.search(_model_id(row))]
    if is_xai(base_url):
        rows = plain_rows(rows)
    rows = [row for row in rows if is_chat_model(row)]
    return [
        DiscoveredModel(
            id=_model_id(row),
            name=row.get("name") or row["id"],
            max_context=next(
                filter(None, (_positive(row.get(name)) for name in _CONTEXT_FIELDS)),
                None,
            ),
            max_output=_positive(row.get("max_output_tokens")),
            input_modalities=_taken_in(row),
            output_modalities=_strings(row.get("output_modalities")),
            reasoning_levels=(
                _strings(_object(row.get("effort")).get("supported_levels"))
                or _strings(row.get("reasoning_efforts"))
            ),
            default_reasoning_level=_reasoning_level(
                _object(row.get("effort")).get("default_level")
            ),
        )
        for row in rows
    ]


# The context size by OpenAI-style services, Kimi, Mistral and vLLM.
_CONTEXT_FIELDS = (
    "context_window",
    "context_length",
    "max_context_length",
    "max_model_len",
)


def _taken_in(row: dict) -> tuple[str, ...]:
    """What a model reads, in the words of its service; empty when it says nothing."""
    architecture = _object(row.get("architecture"))
    told = _strings(row.get("input_modalities") or architecture.get("input_modalities"))
    if told:
        return told
    for sees in (
        row.get("supports_image_in"),
        _object(row.get("capabilities")).get("vision"),
    ):
        if isinstance(sees, bool):
            return ("text", "image") if sees else ("text",)
    return ()


# Efforts OpenRouter accepts for a reasoning model whose own it does not list.
_OPENROUTER_EFFORTS = ("low", "medium", "high")


def _openrouter_levels(row: dict) -> tuple[str, ...]:
    """The thinking levels of an OpenRouter model, from least to most."""
    if "reasoning" not in _strings(row.get("supported_parameters")):
        return ()
    facts = _object(row.get("reasoning"))
    efforts = _strings(facts.get("supported_efforts"))
    listed = {_reasoning_level(one) for one in efforts} - {""}
    if not listed:
        return (
            ("none", *_OPENROUTER_EFFORTS)
            if facts.get("mandatory") is False
            else _OPENROUTER_EFFORTS
        )
    known = [level for level in REASONING_ORDER if level in listed]
    return (*known, *sorted(listed.difference(known)))


def _openrouter_default(row: dict) -> str:
    """The level an OpenRouter model thinks at when a request names none."""
    facts = _object(row.get("reasoning"))
    if True not in (facts.get("mandatory"), facts.get("default_enabled")):
        return ""
    return _reasoning_level(facts.get("default_effort"))


_NON_CHAT_OPENAI = re.compile(
    r"(?:^|[-:])(embedding|moderation|whisper|tts|transcribe|realtime|dall-e|image|sora|babbage|davinci)(?:[-:]|$)"
)


_NON_CHAT_DEDICATED = re.compile(
    r"(?:^|[-_/:.])(?:(?:chat)?gpt-image|dall-e|grok-imagine|imagen|veo|tts|asr|whisper|transcribe|embed\w*|rerank\w*|moderation|realtime|sora)(?:[-_/:.]|$)"
)


_CHAT_CAPABILITIES = {"text", "chat", "completion"}
_OTHER_CAPABILITY = re.compile(r"embed|rerank|audio|image|video|moderation")


def is_chat_model(row: dict[str, Any]) -> bool:
    """Whether a row of an OpenAI-style model list can chat.

    What the row declares counts first; many servers send only an id.
    """
    outputs = _strings(row.get("output_modalities"))
    if outputs:
        return "text" in outputs
    if _object(row.get("capabilities")).get("completion_chat") is False:
        return False
    capabilities = _strings(row.get("capabilities"))
    if _CHAT_CAPABILITIES.intersection(capabilities):
        return True
    if capabilities and all(map(_OTHER_CAPABILITY.match, capabilities)):
        return False
    # llama.cpp also puts "text" here for models that only embed.
    made = _strings(_object(row.get("architecture")).get("output_modalities"))
    if made and "text" not in made:
        return False
    return not _NON_CHAT_DEDICATED.search(_model_id(row).lower())


async def _paged_models(client, kind, base_url):
    gemini = kind == "gemini"
    if gemini:
        url = base_url.removesuffix("/openai") + "/models"
    else:
        url = base_url + ("/models" if base_url.endswith("/v1") else "/v1/models")
    params = {"pageSize": 100} if gemini else {"limit": 100}
    seen = set()
    models = []
    for _ in range(200):
        payload = await _get(client, url, **params)
        for row in _rows(payload, "models" if gemini else "data"):
            if gemini:
                if "generateContent" not in (
                    row.get("supportedGenerationMethods") or []
                ):
                    continue
                model = _model_id(row, "name").removeprefix("models/")
                if not model:
                    raise _unreadable(row)
                models.append(
                    DiscoveredModel(
                        model,
                        row.get("displayName") or model,
                        _positive(row.get("inputTokenLimit")),
                        _positive(row.get("outputTokenLimit")),
                    )
                )
            else:
                model = _model_id(row)
                models.append(
                    DiscoveredModel(
                        model,
                        row.get("display_name") or row.get("name") or model,
                        _positive(row.get("max_input_tokens")),
                        _positive(row.get("max_tokens")),
                    )
                )
        if gemini:
            cursor = payload.get("nextPageToken")
            if cursor is None or cursor == "":
                return models
        else:
            if not payload.get("has_more"):
                return models
            cursor = payload.get("last_id")
        if not isinstance(cursor, str) or not cursor or cursor in seen:
            raise ModelDiscoveryError(words.INCOMPLETE)
        seen.add(cursor)
        params["pageToken" if gemini else "after_id"] = cursor
    raise ModelDiscoveryError(words.INCOMPLETE)


async def _catalog_connection(backend, kind, base_url):
    headers = {"User-Agent": f"KohakuTerrarium/{__version__}"}
    if kind == "codex":
        try:
            tokens = await valid_subscription_tokens()
        except LLMNotConfiguredError as exc:
            raise ModelDiscoveryError(str(exc), 409) from None
        except LoginServiceError as exc:
            raise ModelDiscoveryError(str(exc), 503) from exc
        headers["Authorization"] = f"Bearer {tokens.access_token}"
        if tokens.account:
            headers["ChatGPT-Account-ID"] = tokens.account
        return CODEX_BASE_URL, headers
    key = await asyncio.to_thread(backend_api_key, backend.name, backend.api_key_env)
    optional_key = kind in {"opencode-go", "openrouter"} or (
        kind in {"openai-compatible", "anthropic"} and not backend.api_key_env
    )
    if not key and not optional_key:
        raise ModelDiscoveryError(words.NO_KEY.format(name=backend.name), 409)
    if kind == "anthropic":
        headers["anthropic-version"] = "2023-06-01"
    if key:
        if kind == "mimo":
            headers["api-key"] = key
        elif kind == "gemini":
            headers["x-goog-api-key"] = key
        elif (
            kind == "anthropic"
            and not looks_like_bearer_endpoint(base_url)
            and base_url != "https://api.kimi.com/coding"
        ):
            headers["x-api-key"] = key
        else:
            headers["Authorization"] = f"Bearer {key}"
    return base_url, headers


def _skips_registry(base_url: str) -> bool:
    """Whether models.dev must not be consulted for this catalog endpoint."""
    return base_url == "https://api.openai.com/v1" or is_local_endpoint(base_url)


async def _fill_codex_speed_from_registry(
    models: list[DiscoveredModel],
    transport: "httpx.AsyncBaseTransport | None",
    *,
    refresh: bool = False,
) -> list[DiscoveredModel]:
    """Take only speed tiers from models.dev for Codex catalog rows.

    The Codex catalog and the 1M rule stay the authority for context,
    output, modalities and reasoning levels; models.dev contributes the
    fast/ultrafast modes alone. A registry failure leaves the rows as the
    catalog reported them.
    """
    index = await load_index(transport, refresh=refresh)
    filled = []
    for model in models:
        entry = lookup(index, model.id)
        if entry is None or not entry.speed_tiers:
            filled.append(model)
            continue
        filled.append(
            replace(
                model,
                speed_tiers=entry.speed_tiers,
                registry_fields=model.registry_fields | {"speed_tiers"},
            )
        )
    return filled


async def _fill_from_registry(
    models: list[DiscoveredModel],
    transport: "httpx.AsyncBaseTransport | None",
    *,
    refresh: bool = False,
) -> list[DiscoveredModel]:
    """Override endpoint facts with first-party models.dev entries.

    models.dev values take priority over what the endpoint reports for
    max_context, max_output, modalities, reasoning levels and speed tiers;
    fields the registry lacks keep the endpoint's value. Fields whose final
    value came from the registry are recorded in ``registry_fields`` so
    preset drafts keep built-in KT presets ahead of registry values. Models
    the registry does not know, or a registry that fails to load, leave the
    discovery results exactly as the endpoint reported them.
    """
    index = await load_index(transport, refresh=refresh)
    filled = []
    for model in models:
        entry = lookup(index, model.id)
        if entry is None:
            filled.append(model)
            continue
        updates: dict = {}
        if entry.max_context is not None:
            updates["max_context"] = entry.max_context
        if entry.max_output is not None:
            updates["max_output"] = entry.max_output
        if entry.input_modalities:
            updates["input_modalities"] = entry.input_modalities
        if entry.output_modalities:
            updates["output_modalities"] = entry.output_modalities
        if entry.reasoning_levels:
            updates["reasoning_levels"] = entry.reasoning_levels
        if entry.speed_tiers:
            updates["speed_tiers"] = entry.speed_tiers
        if updates:
            # A registry levels list has no default of its own; an endpoint
            # default naming a level the registry dropped no longer fits.
            if (
                model.default_reasoning_level
                and "reasoning_levels" in updates
                and model.default_reasoning_level not in updates["reasoning_levels"]
            ):
                updates["default_reasoning_level"] = ""
            updates["registry_fields"] = model.registry_fields | frozenset(updates)
            filled.append(replace(model, **updates))
        else:
            filled.append(model)
    return filled


async def _read_catalog(kind, base_url, headers, transport):
    async with async_client(
        transport=transport, timeout=15, follow_redirects=False, headers=headers
    ) as client:
        return await _fetch_catalog(client, kind, base_url)


async def _grok_catalog(transport):
    failure = ModelDiscoveryError(words.NO_GROK, 409)
    async for token in GrokTokens.request_candidates(set()):
        headers = {
            "User-Agent": f"KohakuTerrarium/{__version__}",
            **token.extra_headers,
            "Authorization": f"Bearer {token.access_token}",
        }
        try:
            return await _read_catalog(
                "grok-subscription", token.base_url, headers, transport
            )
        except _CatalogUnauthorized as exc:
            failure = exc
    raise failure


def _needs_registry(kind: str, base_url: str) -> bool:
    """Whether this catalog endpoint's models get models.dev facts."""
    if kind == "codex":
        return True
    return kind == "openai-compatible" and not _skips_registry(base_url)


async def discover_models(
    backend_name: str,
    *,
    transport: "httpx.AsyncBaseTransport | None" = None,
    registry_transport: "httpx.AsyncBaseTransport | None" = None,
    registry_refresh: bool = False,
) -> list[DiscoveredModel]:
    """Read one catalog without sending a prompt or modifying a profile.

    ``registry_refresh`` forwards a user-initiated catalog refresh so the
    models.dev check may revalidate early (after one hour, never during
    backoff); automatic loads always wait out the check interval.
    """
    backend = (await asyncio.to_thread(load_backends)).get(backend_name)
    if backend is None:
        raise ModelDiscoveryError(words.UNKNOWN.format(name=backend_name), 404)
    base_url = interpolate_env_vars(backend.base_url) or ""
    kind = _catalog_kind(backend, base_url)
    if not kind:
        raise ModelDiscoveryError(words.NOT_OFFERED.format(name=backend_name), 400)
    if kind == "package":
        try:
            cls = await asyncio.to_thread(load_backend_class, backend.backend_type)
            models = await cls.discover_models(backend)
        except Exception as exc:
            # Only an error that states what it is has a text meant for the user.
            why = " ".join(str(exc).split()) if stated_refusal(exc) else ""
            raise ModelDiscoveryError(words.PACKAGE_FAILED, answered=why) from None
        if not isinstance(models, list) or not all(
            isinstance(model, DiscoveredModel)
            and isinstance(model.id, str)
            and model.id.strip()
            for model in models
        ):
            raise ModelDiscoveryError(words.PACKAGE_FAILED)
    elif kind == "grok-subscription":
        models = await _grok_catalog(transport)
    else:
        base_url, headers = await _catalog_connection(
            backend, kind, base_url.rstrip("/")
        )
        if transport is None and is_near(base_url) and not await listens(base_url):
            raise NothingAnswers()
        # Start the models.dev download concurrently with the catalog read
        # so the ~3 s cold registry fetch overlaps the provider round trip
        # instead of running after it. The flag threads a user-initiated
        # refresh (early recheck after 1 h, never during backoff) through;
        # nothing is fetched at startup — a discovery is the only trigger.
        # When the registry is not consulted for this backend no request
        # happens at all.
        if _needs_registry(kind, base_url):
            prefetch = asyncio.ensure_future(
                load_index(registry_transport, refresh=registry_refresh)
            )
            try:
                models = await _read_catalog(kind, base_url, headers, transport)
            except BaseException:
                # A provider failure must not cancel the registry download:
                # with no cached data a cancelled prefetch records no
                # checked_at and no backoff, so every retry would hit
                # models.dev again. Let it finish detached (it never raises
                # and its result lands in the cache) while the error
                # propagates to the caller.
                _BACKGROUND_TASKS.add(prefetch)
                prefetch.add_done_callback(_BACKGROUND_TASKS.discard)
                prefetch.add_done_callback(_swallow_task_error)
                raise
            # The prefetch either lands the registry data or records the
            # backoff; the fills below then serve from the merged cache.
            await asyncio.gather(prefetch, return_exceptions=True)
        else:
            models = await _read_catalog(kind, base_url, headers, transport)
        if kind == "codex":
            # Codex rows keep the catalog's own facts; models.dev only adds
            # the fast/ultrafast speed modes.
            models = await _fill_codex_speed_from_registry(
                models, registry_transport, refresh=registry_refresh
            )
        elif kind == "openai-compatible" and not _skips_registry(base_url):
            # Custom OpenAI-compatible endpoints list bare IDs; first-party
            # models.dev facts take priority over what the endpoint reports.
            # The official OpenAI catalog and local servers are skipped: the
            # former already has reasoning defaults, the latter serves
            # weights whose limits the registry knows nothing about.
            models = await _fill_from_registry(
                models, registry_transport, refresh=registry_refresh
            )
    unique = {}
    for model in models:
        unique.setdefault(model.id, model)
    return list(unique.values())


def suggested_presets(provider: str, models: list[DiscoveredModel]) -> list[dict]:
    """Preset drafts in catalog order for the models ``provider`` reported."""
    return suggest_drafts(provider, models)
