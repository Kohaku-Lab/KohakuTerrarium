"""Anthropic-compatible Messages API provider using the official SDK.

Translate internal conversations to Anthropic Messages while preserving blocks.
"""

import asyncio
import importlib.util
from functools import partial
from typing import Any, AsyncIterator

from kohakuterrarium.llm.anthropic.binding import (
    THINKING_BLOCK_TYPES,
    is_binding_refusal,
    tolerate_stale_thinking,
    with_beta,
)
from kohakuterrarium.llm.anthropic.format import (
    ADDED_TOOLS_BETA,
    ANTHROPIC_KNOWN_BODY_FIELDS,
    INTERNAL_EXTRA_KEYS,
    KT_CONTENT_KEY,
    SAMPLING_FIELDS,
    anthropic_tools,
    apply_delta,
    block_to_dict,
    is_anthropic_api_endpoint,
    looks_like_bearer_endpoint,
    mark_system_cache,
    mark_tail_cache,
    normalise_started_block,
    ordered_blocks,
    prepare_messages,
    tool_calls_from_blocks,
    merge_usage,
    usage_to_dict,
)
from kohakuterrarium.llm.anthropic.images import (
    ANTHROPIC_REQUEST_BYTES,
    prepare_anthropic_images,
    prepare_anthropic_request,
)
from kohakuterrarium.llm.anthropic.models import (
    fit_thinking,
    model_accepts_sampling,
    takes_system_between,
)
from kohakuterrarium.llm.anthropic.outcome import TRUNCATED, ensure_usable
from kohakuterrarium.llm.cache_lifetime import anthropic_lifetime, anthropic_promise
from kohakuterrarium.llm.profiles.api_keys import backend_api_key, get_api_key
from kohakuterrarium.llm.base import (
    BaseLLMProvider,
    ChatResponse,
    LLMConfig,
    NativeToolCall,
    OverflowRecoveryState,
    ToolSchema,
)
from kohakuterrarium.llm.client_slot import ClientSlot, SdkClientMixin
from kohakuterrarium.llm.endpoint import is_near, near_patience
from kohakuterrarium.llm.openai.sanitize import log_request_shape, strip_surrogates
from kohakuterrarium.llm.recovery.errors import (
    RetryPolicy,
    classify_openai_error,
    retry_delay,
)
from kohakuterrarium.llm.responses.ws_options import request_max_bytes
from kohakuterrarium.llm.room import room_of
from kohakuterrarium.llm.served import Served
from kohakuterrarium.llm.stream.closing import closed_after
from kohakuterrarium.llm.stream.foreign import FirstWords
from kohakuterrarium.llm.stream.calls import calls_begun
from kohakuterrarium.llm.stream.replay import ReplayFilter
from kohakuterrarium.llm.stream.signs import (
    Sign,
    sign_hooks,
    tell_again,
    tell_sign,
)
from kohakuterrarium.llm.stream.tool_progress import ToolCallProgress
from kohakuterrarium.llm.stream.segments import inject_anthropic_segments
from kohakuterrarium.utils.config_dir import to_run
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.outside.clients import sdk_client

AsyncAnthropic = deferred("anthropic:AsyncAnthropic")
Omit = deferred("anthropic:Omit")
Timeout = deferred("anthropic:Timeout")
HAS_ANTHROPIC = importlib.util.find_spec("anthropic") is not None

logger = get_logger(__name__)

ANTHROPIC_BASE_URL = "https://api.anthropic.com"

# Some servers refuse an answer limit that has no room beside the prompt.
_SHORTEST_ANSWER = 512


def _answer_limit(request: dict[str, Any], room: int) -> int:
    """The tokens an answer to ``request`` may have in a context of ``room`` tokens."""
    parts = [request.get(part) for part in ("system", "messages", "tools")]
    left = room - _text_bytes(parts) // 3
    return min(request["max_tokens"], max(_SHORTEST_ANSWER, left))


def _text_bytes(value: Any) -> int:
    """The size of all text in ``value``, without the data of pictures."""
    match value:
        case str():
            return len(value.encode("utf-8", "replace"))
        case list():
            return sum(map(_text_bytes, value))
        case dict():
            kept = {key: one for key, one in value.items() if key != "data"}
            return sum(len(key) + _text_bytes(one) for key, one in kept.items())
    return 0


class AnthropicProvider(SdkClientMixin, BaseLLMProvider):
    """Anthropic Messages API provider using ``anthropic.AsyncAnthropic``."""

    # The model whose replayed thinking blocks the API has refused.
    _stale_thinking_model: str | None = None
    # The model whose configured thinking setting was last replaced.
    _fitted_thinking_model: str | None = None

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "",
        base_url: str | None = ANTHROPIC_BASE_URL,
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        timeout: float = 300.0,
        extra_headers: dict[str, str] | None = None,
        extra_body: dict[str, Any] | None = None,
        max_retries: int = 3,
        service_tier: str | None = None,
        retry_policy: RetryPolicy | dict[str, Any] | None = None,
        auth_as_bearer: bool | None = None,
    ):
        super().__init__(
            LLMConfig(
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                retry_policy=retry_policy,
            )
        )
        if not HAS_ANTHROPIC:
            raise ImportError(
                "anthropic not installed. Install with: pip install anthropic"
            )
        if not api_key:
            login = to_run("kt login <provider>", "'")
            raise ValueError(
                "API key is required. Set ANTHROPIC_API_KEY or configure a "
                f"provider key with {login}."
            )

        self.extra_body = dict(extra_body or {})
        self._request_max_bytes = request_max_bytes(
            self.extra_body, ANTHROPIC_REQUEST_BYTES
        )
        self._retry_policy = RetryPolicy.from_value(
            {"max_retries": max_retries} if retry_policy is None else retry_policy
        )
        self._api_key = api_key
        self.base_url = base_url or ANTHROPIC_BASE_URL
        self._timeout = timeout
        self._extra_headers = dict(extra_headers or {})
        # The SDK does not retry on its own; the policy above does.
        self._max_retries = 0
        self._service_tier = service_tier
        self._last_usage: dict[str, int] = {}
        self._last_tool_calls: list[NativeToolCall] = []
        self._last_assistant_extra_fields: dict[str, Any] = {}
        self.prompt_cache_key: str | None = None

        inferred_bearer = self.extra_body.get("auth_as_bearer")
        self.auth_as_bearer = (
            bool(inferred_bearer) if auth_as_bearer is None else bool(auth_as_bearer)
        )
        if auth_as_bearer is None and looks_like_bearer_endpoint(self.base_url):
            self.auth_as_bearer = True

        self._client_slot = ClientSlot(self._new_client)
        logger.debug(
            "AnthropicProvider initialized",
            model=model,
            base_url=self.base_url,
            auth_as_bearer=self.auth_as_bearer,
        )

    def cache_lifetime(self) -> float:
        return anthropic_lifetime(self.extra_body)

    def cache_promise(self) -> float | None:
        if not is_anthropic_api_endpoint(self.base_url):
            return None
        return anthropic_promise(self.config.model, self.extra_body)

    def _can_add_tools(self) -> bool:
        return is_anthropic_api_endpoint(self.base_url) and takes_system_between(
            self.config.model
        )

    def _new_client(self) -> Any:
        """Build an SDK client for the current key and auth shape."""
        default_headers = dict(self._extra_headers)
        if self.auth_as_bearer:
            default_headers.setdefault("X-Api-Key", Omit())
        return AsyncAnthropic(
            api_key=None if self.auth_as_bearer else self._api_key,
            auth_token=self._api_key if self.auth_as_bearer else None,
            base_url=self.base_url,
            timeout=self._patience(),
            max_retries=self._max_retries,
            default_headers=default_headers,
            http_client=sdk_client(
                "anthropic", timeout=self._timeout, event_hooks=sign_hooks()
            ),
        )

    def _patience(self) -> Any:
        """How long the client waits for the next words of an answer."""
        if not is_near(self.base_url):
            return self._timeout
        return near_patience(Timeout, self._timeout)

    async def learn_room(self) -> Served | None:
        root = self.base_url.rstrip("/").removesuffix("/v1")
        return await self._ask_room(f"{root}/v1", self._api_key)

    def stop_retrying(self) -> None:
        super().stop_retrying()
        self._max_retries = 0
        if self._client_slot.made:
            self._client = self._client.with_options(max_retries=0)
        else:
            self._replace_client()

    async def close(self) -> None:
        await self._close_clients()

    def with_model(self, name: str) -> "AnthropicProvider":
        """Return a sibling provider using the same SDK client."""
        if not name or name == self.config.model:
            return self
        clone = object.__new__(AnthropicProvider)
        BaseLLMProvider.__init__(
            clone,
            LLMConfig(
                model=name,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
                retry_policy=self._retry_policy,
            ),
        )
        clone.extra_body = dict(self.extra_body)
        clone._request_max_bytes = self._request_max_bytes
        self.share_request_ceiling(clone)
        clone._retry_policy = self._retry_policy
        clone._api_key = self._api_key
        clone.base_url = self.base_url
        clone._timeout = self._timeout
        clone._extra_headers = dict(self._extra_headers)
        clone._max_retries = self._max_retries
        clone._service_tier = self._service_tier
        clone._last_usage = {}
        clone._last_tool_calls = []
        clone._last_assistant_extra_fields = {}
        clone._emergency_drop_callbacks = list(self._emergency_drop_callbacks)
        clone.prompt_cache_key = self.prompt_cache_key
        clone.auth_as_bearer = self.auth_as_bearer
        clone._client_slot = self._client_slot
        clone.provider_name = getattr(self, "provider_name", clone.provider_name)
        clone.provider_native_tools = getattr(
            self, "provider_native_tools", clone.provider_native_tools
        )
        credential_provider = getattr(self, "_credential_provider", "")
        if credential_provider:
            clone._credential_provider = credential_provider
            if hasattr(self, "_credential_env"):
                clone._credential_env = self._credential_env
        clone.keys = self.keys
        clone.told_window = self.told_window
        if hasattr(self, "_profile_max_context"):
            clone._profile_max_context = self._profile_max_context
        return clone

    def reload_credentials(self) -> bool:
        """Rotate credentials while preserving the endpoint's original auth shape."""
        if self.keys is not None:
            return self._take_first_key()
        lookup_key = getattr(self, "_credential_provider", "") or self.provider_name
        if not lookup_key:
            return False
        new_key = (
            backend_api_key(lookup_key, self._credential_env)
            if hasattr(self, "_credential_env")
            else get_api_key(lookup_key)
        )
        if not new_key or new_key == self._api_key:
            return False
        self._api_key = new_key
        old = self._replace_client()
        try:
            loop = asyncio.get_running_loop()
            if old is not None:
                loop.create_task(old.close())
        except RuntimeError:
            pass
        logger.info(
            "AnthropicProvider credentials reloaded",
            provider=lookup_key,
        )
        return True

    async def _stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[ToolSchema] | None = None,
        provider_native_tools: list[Any] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        """Stream Anthropic output with classified retries and overflow recovery."""
        current = messages
        attempt = 0
        overflow_state = OverflowRecoveryState()
        replay = ReplayFilter()
        binding_retried = False
        while True:
            replay.begin_attempt()
            try:
                raw = self._raw_stream_chat(current, tools=tools, **kwargs)
                async with closed_after(raw):
                    async for chunk in raw:
                        if text := replay.feed(chunk):
                            yield text
                return
            except Exception as exc:
                if calls_begun(repeats=self._retry_policy.repeats(exc, attempt)):
                    raise
                if not binding_retried and is_binding_refusal(exc):
                    binding_retried = True
                    self._remember_stale_thinking(kwargs)
                    continue
                cls = classify_openai_error(exc)
                replacement = await self._recover_context(
                    cls, exc, current, overflow_state
                )
                if replacement is not None:
                    current = replacement
                    continue
                if (
                    cls in self._retry_policy.retry_classes
                    and attempt < self._retry_policy.max_retries
                ):
                    attempt += 1
                    delay = retry_delay(exc, attempt, self._retry_policy)
                    logger.warning(
                        "provider_retry",
                        attempt=attempt,
                        error_class=cls.value,
                        delay=delay,
                        error=str(exc),
                    )
                    tell_again(attempt, self._retry_policy.max_retries)
                    await asyncio.sleep(delay)
                    continue
                raise

    def _remember_stale_thinking(self, call_kwargs: dict[str, Any]) -> None:
        self._stale_thinking_model = call_kwargs.get("model", self.config.model)
        logger.warning(
            "provider_stale_thinking",
            model=self._stale_thinking_model,
        )

    async def _raw_stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[ToolSchema] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        self._last_tool_calls = []
        self._begin_usage()
        self._last_assistant_extra_fields = {}

        create_kwargs = await asyncio.to_thread(
            self._build_create_kwargs, messages, tools=tools, stream=True, **kwargs
        )
        logger.debug(
            "Anthropic API request",
            model=create_kwargs["model"],
            messages=len(create_kwargs["messages"]),
            has_system=bool(create_kwargs.get("system")),
            tools=len(create_kwargs.get("tools") or []),
        )
        log_request_shape(
            "Starting Anthropic streaming request",
            create_kwargs["model"],
            create_kwargs["messages"],
        )

        await self._client_ready()
        stream = await self._open_client().messages.create(**create_kwargs)
        blocks: dict[int, dict[str, Any]] = {}
        stop_reason = ""
        stop_details = None
        progress = ToolCallProgress()
        first, came = FirstWords(stream), False

        async with closed_after(stream):
            async for event in first.events(self.base_url, self._api_key):
                came = True
                event_type = getattr(event, "type", "")
                if event_type == "message_start":
                    msg = getattr(event, "message", None)
                    self._last_usage = merge_usage(
                        self._last_usage, getattr(msg, "usage", None)
                    )
                    continue
                if event_type == "content_block_start":
                    idx = int(getattr(event, "index", len(blocks)))
                    blocks[idx] = normalise_started_block(
                        block_to_dict(getattr(event, "content_block", None))
                    )
                    if blocks[idx].get("type") in THINKING_BLOCK_TYPES:
                        tell_sign(Sign.THINKS)
                    continue
                if event_type == "content_block_delta":
                    idx = int(getattr(event, "index", len(blocks)))
                    piece = apply_delta(
                        blocks.setdefault(idx, {}), getattr(event, "delta", None)
                    )
                    if piece:
                        yield strip_surrogates(piece)
                    block = blocks[idx]
                    if block.get("type") == "tool_use":
                        await progress.update(
                            idx,
                            block.get("name", ""),
                            len(block.get("_partial_json", "")),
                            partial(block.get, "_partial_json", ""),
                        )
                    continue
                if event_type == "message_delta":
                    delta = getattr(event, "delta", None)
                    stop_reason = getattr(delta, "stop_reason", "") or stop_reason
                    stop_details = getattr(delta, "stop_details", None) or stop_details
                    usage = getattr(event, "usage", None)
                    if usage is not None:
                        self._last_usage = merge_usage(self._last_usage, usage)
                    continue

        if not came:
            first.check()
        content_blocks = ordered_blocks(blocks)
        self._answer_cut = stop_reason in TRUNCATED
        ensure_usable(
            stop_reason,
            stop_details,
            content_blocks,
            model=create_kwargs["model"],
            max_tokens=create_kwargs["max_tokens"],
        )
        self._last_tool_calls = tool_calls_from_blocks(content_blocks)
        if content_blocks:
            self._last_assistant_extra_fields = inject_anthropic_segments(
                {KT_CONTENT_KEY: content_blocks}, content_blocks
            )
        self._log_token_usage()
        if stop_reason:
            logger.debug("Anthropic stream completed", stop_reason=stop_reason)
        logger.debug(
            "Anthropic native tool calls received",
            count=len(self._last_tool_calls),
            tools=[tc.name for tc in self._last_tool_calls],
        )

    async def _complete_chat(
        self,
        messages: list[dict[str, Any]],
        **kwargs: Any,
    ) -> ChatResponse:
        current = messages
        attempt = 0
        overflow_state = OverflowRecoveryState()
        binding_retried = False
        while True:
            try:
                return await self._raw_complete_chat(current, **kwargs)
            except Exception as exc:
                if not binding_retried and is_binding_refusal(exc):
                    binding_retried = True
                    self._remember_stale_thinking(kwargs)
                    continue
                cls = classify_openai_error(exc)
                replacement = await self._recover_context(
                    cls, exc, current, overflow_state
                )
                if replacement is not None:
                    current = replacement
                    continue
                if (
                    cls in self._retry_policy.retry_classes
                    and attempt < self._retry_policy.max_retries
                ):
                    attempt += 1
                    delay = retry_delay(exc, attempt, self._retry_policy)
                    logger.warning(
                        "provider_retry",
                        attempt=attempt,
                        error_class=cls.value,
                        delay=delay,
                        error=str(exc),
                    )
                    await asyncio.sleep(delay)
                    continue
                raise

    async def _raw_complete_chat(
        self,
        messages: list[dict[str, Any]],
        **kwargs: Any,
    ) -> ChatResponse:
        self._last_tool_calls = []
        self._begin_usage()
        self._last_assistant_extra_fields = {}

        create_kwargs = await asyncio.to_thread(
            self._build_create_kwargs, messages, stream=False, **kwargs
        )
        log_request_shape(
            "Starting Anthropic non-streaming request",
            create_kwargs["model"],
            create_kwargs["messages"],
        )
        await self._client_ready()
        response = await self._open_client().messages.create(**create_kwargs)
        content_blocks = [
            block_to_dict(block) for block in getattr(response, "content", [])
        ]
        self._last_usage = usage_to_dict(getattr(response, "usage", None))
        self._answer_cut = getattr(response, "stop_reason", None) in TRUNCATED
        ensure_usable(
            getattr(response, "stop_reason", None),
            getattr(response, "stop_details", None),
            content_blocks,
            model=create_kwargs["model"],
            max_tokens=create_kwargs["max_tokens"],
        )
        self._last_tool_calls = tool_calls_from_blocks(content_blocks)
        if content_blocks:
            self._last_assistant_extra_fields = inject_anthropic_segments(
                {KT_CONTENT_KEY: content_blocks}, content_blocks
            )
        self._log_token_usage()
        text = "".join(
            str(block.get("text", ""))
            for block in content_blocks
            if block.get("type") == "text"
        )
        return ChatResponse(
            content=strip_surrogates(text),
            finish_reason=getattr(response, "stop_reason", None) or "unknown",
            usage=self._last_usage,
            model=getattr(response, "model", None) or create_kwargs["model"],
        )

    def _log_token_usage(self) -> None:
        if not self._last_usage:
            return
        logger.debug(
            "Anthropic request completed",
            tokens_in=self._last_usage.get("prompt_tokens"),
            tokens_out=self._last_usage.get("completion_tokens"),
            cache_creation=self._last_usage.get("cache_creation_input_tokens"),
            cache_read=self._last_usage.get("cache_read_input_tokens"),
        )

    def _with_prompt_cache_markers(
        self, create_kwargs: dict[str, Any], lifetime: Any = None
    ) -> dict[str, Any]:
        updated = dict(create_kwargs)
        used = 0
        if "system" in updated:
            updated["system"] = mark_system_cache(updated["system"], lifetime)
            used += 1
        messages = updated.get("messages")
        if isinstance(messages, list):
            updated["messages"] = mark_tail_cache(messages, max(0, 4 - used), lifetime)
        return updated

    def _apply_thinking(self, model: str, extra: dict[str, Any]) -> dict[str, Any]:
        """Settings whose ``thinking`` the model accepts, reported once per model."""
        fitted = fit_thinking(model, extra)
        if fitted is not extra and self._fitted_thinking_model != model:
            self._fitted_thinking_model = model
            logger.warning(
                "Thinking setting not accepted by the model; using adaptive thinking",
                model=model,
                configured=extra["thinking"].get("type"),
                effort=(fitted.get("output_config") or {}).get("effort"),
            )
        return fitted

    def _apply_sampling(
        self, model: str, extra: dict[str, Any], call_kwargs: dict[str, Any]
    ) -> None:
        """Route sampling settings into ``extra`` (SDK 1.x takes them only there).

        A per-call temperature beats ``extra_body`` beats the provider default.
        Models that reject sampling parameters get none of them.
        """
        sampling = {key: extra.pop(key) for key in SAMPLING_FIELDS if key in extra}
        if "temperature" in call_kwargs:
            temperature = call_kwargs["temperature"]
        else:
            temperature = sampling.get("temperature", self.config.temperature)
        sampling.pop("temperature", None)
        if temperature is not None:
            sampling["temperature"] = temperature
        if not sampling:
            return
        if model_accepts_sampling(model):
            extra.update(sampling)
        else:
            logger.debug(
                "Dropping sampling parameters", model=model, dropped=sorted(sampling)
            )

    def _build_create_kwargs(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[ToolSchema] | None = None,
        stream: bool,
        **kwargs: Any,
    ) -> dict[str, Any]:
        system, anthropic_messages = prepare_messages(messages)
        anthropic_messages = prepare_anthropic_images(anthropic_messages)
        create_kwargs: dict[str, Any] = {
            "model": kwargs.get("model", self.config.model),
            "messages": anthropic_messages,
            "max_tokens": kwargs.get("max_tokens", self.config.max_tokens) or 4096,
            "stream": stream,
        }
        if system:
            create_kwargs["system"] = system
        stop = kwargs.get("stop")
        if stop:
            create_kwargs["stop_sequences"] = stop
        if tools:
            create_kwargs["tools"] = anthropic_tools(tools)

        if (room := room_of(self)).small:
            create_kwargs["max_tokens"] = _answer_limit(create_kwargs, room.tokens)

        merged_extra = {**self.extra_body}
        merged_extra.update(kwargs.get("extra_body") or {})
        disable_cache = bool(merged_extra.get("disable_prompt_caching"))
        cache_lifetime = merged_extra.get("prompt_cache_ttl")
        for key in list(INTERNAL_EXTRA_KEYS):
            merged_extra.pop(key, None)
        merged_extra = self._apply_thinking(create_kwargs["model"], merged_extra)
        self._apply_sampling(create_kwargs["model"], merged_extra, kwargs)
        for key in list(ANTHROPIC_KNOWN_BODY_FIELDS):
            if key in merged_extra:
                create_kwargs[key] = merged_extra.pop(key)
        extra_headers = merged_extra.pop("extra_headers", None)
        if extra_headers:
            create_kwargs["extra_headers"] = dict(extra_headers)
        if self._service_tier and "service_tier" not in create_kwargs:
            create_kwargs["service_tier"] = self._service_tier
        if not disable_cache and is_anthropic_api_endpoint(self.base_url):
            create_kwargs = self._with_prompt_cache_markers(
                create_kwargs, cache_lifetime
            )
        if merged_extra:
            create_kwargs["extra_body"] = merged_extra
        if any(m["role"] == "system" for m in create_kwargs["messages"]):
            create_kwargs = with_beta(
                create_kwargs, self._extra_headers, ADDED_TOOLS_BETA
            )
        if create_kwargs["model"] == self._stale_thinking_model:
            create_kwargs = tolerate_stale_thinking(create_kwargs, self._extra_headers)
        create_kwargs, self._last_request_measure = prepare_anthropic_request(
            create_kwargs, max_bytes=self._request_byte_target()
        )
        return create_kwargs
