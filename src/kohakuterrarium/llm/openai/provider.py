"""
Provide streaming and complete chat access to OpenAI-compatible endpoints.
"""

import asyncio
import json
from contextlib import aclosing
from copy import deepcopy
from functools import partial
from typing import Any, AsyncIterator
from uuid import uuid4

from kohakuterrarium import __version__
from kohakuterrarium.launcher.outside.proxies import proxy_for
from kohakuterrarium.llm.dialect import resolve_api_dialect
from kohakuterrarium.llm.responses import ws_options
from kohakuterrarium.llm.anthropic.cache import apply_anthropic_cache_markers
from kohakuterrarium.llm.anthropic.models import claude_version
from kohakuterrarium.llm.cache_lifetime import (
    anthropic_lifetime,
    anthropic_promise,
    openai_lifetime,
    openai_promise,
)
from kohakuterrarium.llm.profiles.api_keys import backend_api_key, get_api_key
from kohakuterrarium.llm.base import (
    BaseLLMProvider,
    ChatResponse,
    LLMConfig,
    OverflowRecoveryState,
    ToolSchema,
    added_schemas,
)
from kohakuterrarium.llm.client_slot import ClientSlot, SdkClientMixin
from kohakuterrarium.llm.endpoint import is_near, near_patience
from kohakuterrarium.llm.media.artifacts import resolve_message_image_urls
from kohakuterrarium.llm.media.played import PLAYED, SOUND, only_kinds
from kohakuterrarium.llm.openai.helpers import (
    TOOL_CALL_EXTRA_KEY,
    collect_tool_call_extra,
    delta_field,
    delta_thinks,
    delta_field_present,
    extract_usage,
    log_token_usage,
    merge_reasoning_detail_stream,
    move_tool_result_images,
    move_tool_result_recordings,
    normalize_stateful_assistant_fields,
    pack_reasoning_fields,
    restore_tool_call_extra,
    tool_call_extra,
    tool_call_from_pending,
    tool_calls_from_message,
)
from kohakuterrarium.llm.openai.manners import CALLS_IN_TEXT, manners_of
from kohakuterrarium.llm.openai.outcome import ChatOutcome, ensure_answered
from kohakuterrarium.llm.openai.sanitize import (
    log_request_shape,
    strip_internal_message_fields,
    strip_kt_extras,
)
from kohakuterrarium.llm.openai.text_calls import TextCalls
from kohakuterrarium.llm.openai.thinking import (
    AnswerReader,
    kept_thinking,
    restore_thinking,
)
from kohakuterrarium.llm.openai.tool_calls import ToolCallAccumulator
from kohakuterrarium.llm.served import Served
from kohakuterrarium.llm.stream.calls import calls_begun
from kohakuterrarium.llm.stream.replay import ReplayFilter
from kohakuterrarium.llm.stream.signs import (
    Sign,
    sign_hooks,
    tell_again,
    tell_sign,
)
from kohakuterrarium.llm.stream.tool_progress import ToolCallProgress
from kohakuterrarium.llm.stream.segments import TurnSegmentsBuilder
from kohakuterrarium.llm.openai.ws import stream_ws_turn
from kohakuterrarium.llm.recovery.errors import (
    RetryPolicy,
    classify_openai_error,
    own_words,
    retry_delay,
)
from kohakuterrarium.llm.recovery.loading import Loading
from kohakuterrarium.llm.recovery.outcome import declined_by_error
from kohakuterrarium.llm.responses.sealed import refuses_sealed
from kohakuterrarium.llm.responses.ws import ResponsesWSError, ResponsesWSSession
from kohakuterrarium.llm.responses.ws_recovery import (
    WSRecovery,
    fresh_recovery,
    server_rejected,
)
from kohakuterrarium.llm.responses.models import model_takes_added_tools
from kohakuterrarium.llm.responses.tools import prepare_request_tools
from kohakuterrarium.llm.stream.closing import closed_after
from kohakuterrarium.llm.stream.foreign import FirstWords, unreadable
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.outside.clients import sdk_client

AsyncOpenAI = deferred("openai:AsyncOpenAI")
Timeout = deferred("openai:Timeout")

logger = get_logger(__name__)

# Canonical endpoints used by built-in profiles.
OPENAI_BASE_URL = "https://api.openai.com/v1"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
# Services whose documentation says how long they keep a prompt, or pass it on.
_NAMES_ITS_CACHE = ("api.openai.com", "openrouter.ai", "api.anthropic.com")

_GOOGLE_SOUNDS = frozenset(
    f"{SOUND}/{name}" for name in ("aac", "aiff", "flac", "m4a", "ogg")
)


class OpenAIProvider(SdkClientMixin, BaseLLMProvider):
    """OpenAI-compatible provider with retries, tools, caching, and reasoning echo."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "",
        base_url: str = OPENAI_BASE_URL,
        *,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        timeout: float = 300.0,
        extra_headers: dict[str, str] | None = None,
        extra_body: dict[str, Any] | None = None,
        max_retries: int = 3,
        echo_reasoning: bool = True,
        retry_policy: RetryPolicy | dict[str, Any] | None = None,
        websocket_mode: bool = False,
        api_dialect: str | None = None,
    ):
        """Configure the client, using max_retries when retry_policy is omitted."""
        super().__init__(
            LLMConfig(
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                retry_policy=retry_policy,
            )
        )

        self.extra_body = extra_body or {}
        self._ws_connection_options = ws_options.build_websocket_connection_options(
            self.extra_body.get("websocket_connection_options"), timeout=timeout
        )
        self._websocket_mode = bool(
            websocket_mode or self.extra_body.get("websocket_mode")
        )
        self._ws_session: ResponsesWSSession | None = None
        self.sealed_refused = False
        self._ws_session_options = ws_options.build_ws_session_options(self.extra_body)
        self._request_max_bytes = ws_options.request_max_bytes(self.extra_body)
        self.echo_reasoning = bool(echo_reasoning)
        self._retry_policy = RetryPolicy.from_value(
            {"max_retries": max_retries} if retry_policy is None else retry_policy
        )
        self._api_key = api_key
        self._base_url_input = base_url
        self._timeout = timeout
        self._extra_headers = extra_headers or {}
        self._max_retries = 0
        self._last_usage: dict[str, int] = {}
        self._last_assistant_extra_fields: dict[str, Any] = {}
        self.prompt_cache_key: str | None = None
        self.base_url: str = base_url or ""
        self.api_dialect = resolve_api_dialect(api_dialect, self.base_url)

        if not api_key:
            raise ValueError(
                "API key is required. "
                "Set OPENROUTER_API_KEY or OPENAI_API_KEY environment variable."
            )

        self._go_session = uuid4().hex if self.api_dialect == "opencode-go" else None
        self._client_slot = ClientSlot(self._new_client)

        # Report caching once at construction rather than on every request.
        anthropic = self.api_dialect == "anthropic"
        disabled = bool(self.extra_body.get("disable_prompt_caching"))
        if anthropic and not disabled:
            logger.info("Anthropic prompt caching auto-enabled", base_url=self.base_url)
        elif anthropic and disabled:
            logger.info(
                "Anthropic prompt caching disabled via extra_body flag",
                base_url=self.base_url,
            )

        logger.debug(
            "OpenAIProvider initialized (SDK)",
            model=model,
            base_url=base_url,
        )

    def cache_lifetime(self) -> float:
        if self._is_claude():
            return anthropic_lifetime(self._claude_settings())
        return openai_lifetime(self.config.model, self.extra_body)

    def cache_promise(self) -> float | None:
        address = self.base_url.lower()
        if not any(known in address for known in _NAMES_ITS_CACHE):
            return None
        if self._is_claude():
            if self.api_dialect != "anthropic" and not self._takes_cache_marks():
                return None
            return anthropic_promise(self.config.model, self._claude_settings())
        return openai_promise(self.config.model, self.extra_body)

    def _is_claude(self) -> bool:
        return self.api_dialect == "anthropic" or bool(
            claude_version(self.config.model)
        )

    def _claude_settings(self) -> dict[str, Any]:
        """The settings, with the lifetime of the cache mark as Anthropic's API has it."""
        mark = self.extra_body.get("cache_control")
        chosen = mark.get("ttl") if isinstance(mark, dict) else None
        return {**self.extra_body, "prompt_cache_ttl": chosen}

    def _can_add_tools(self) -> bool:
        return (
            self._websocket_mode
            and "api.openai.com" in self.base_url.lower()
            and model_takes_added_tools(self.config.model)
        )

    @property
    def plays(self) -> frozenset[str]:
        """The Responses API has a place for sounds, Chat Completions for both."""
        return frozenset({SOUND}) if self._websocket_mode else self._chat_plays()

    def _chat_plays(self) -> frozenset[str]:
        """The kinds of recordings that Chat Completions of this service takes."""
        if self.api_dialect == "anthropic":
            return frozenset()
        if "api.openai.com" in self.base_url.lower():
            # The models from GPT-6 on hear only through the Responses API.
            hears = not self.config.model.startswith("gpt-6")
            return frozenset({SOUND}) if hears else frozenset()
        if self.api_dialect == "gemini":
            return frozenset({SOUND})
        # OpenRouter passes any format on, and Google's models take these.
        google = self.config.model.startswith("google/")
        takes_more = google and "openrouter.ai" in self.base_url.lower()
        return PLAYED | _GOOGLE_SOUNDS if takes_more else PLAYED

    def _new_client(self) -> Any:
        """Build an SDK client for the current key and endpoint."""
        return AsyncOpenAI(
            api_key=self._api_key,
            base_url=self._base_url_input,
            timeout=self._patience(),
            max_retries=self._max_retries,
            default_headers=self._extra_headers,
            http_client=sdk_client(
                "openai", timeout=self._timeout, event_hooks=sign_hooks()
            ),
        )

    def _patience(self) -> Any:
        """How long the client waits for the next words of an answer.

        A model of one's own may read a long prompt for many minutes before the first.
        """
        if self._websocket_mode or not is_near(self.base_url):
            return self._timeout
        return near_patience(Timeout, self._timeout)

    def prepare_client(self) -> None:
        """Also import the part of the SDK that the first request goes through."""
        client = self._open_client()
        _ = client.responses if self._websocket_mode else client.chat.completions

    async def close(self) -> None:
        """Close the WebSocket session and the HTTP client unless a fork borrows it."""
        if self._ws_session is not None:
            await self._ws_session.close()
            self._ws_session = None
        await self._close_clients()

    def bind_ephemeral_session(self, session_id: str) -> None:
        """Use the owning chat's ID when Go needs routing without a saved session."""
        if self._go_session:
            self._go_session = session_id

    def _reset_fork_state(self) -> None:
        self._ws_session = None
        if self._go_session:
            self._go_session = uuid4().hex
            self.prompt_cache_key = None

    def keep_cache_route(self, origin: Any) -> None:
        self._go_session = origin._go_session
        self.prompt_cache_key = origin.prompt_cache_key

    def with_model(self, name: str) -> "OpenAIProvider":
        """Return a sibling provider using the same SDK client."""
        if not name or name == self.config.model:
            return self
        clone = object.__new__(OpenAIProvider)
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
        clone._websocket_mode = self._websocket_mode
        clone._ws_connection_options = dict(self._ws_connection_options)
        clone._ws_session_options = dict(self._ws_session_options)
        clone._request_max_bytes = self._request_max_bytes
        self.share_request_ceiling(clone)
        clone._ws_session = None
        clone.sealed_refused = self.sealed_refused
        clone.echo_reasoning = self.echo_reasoning
        clone._retry_policy = self._retry_policy
        clone._api_key = self._api_key
        clone._base_url_input = self._base_url_input
        clone._timeout = self._timeout
        clone._extra_headers = dict(self._extra_headers)
        clone._max_retries = self._max_retries
        clone._last_usage = {}
        clone._last_tool_calls = []
        clone._last_assistant_extra_fields = {}
        clone._emergency_drop_callbacks = list(self._emergency_drop_callbacks)
        clone._go_session = self._go_session
        clone.prompt_cache_key = self.prompt_cache_key
        clone.base_url = self.base_url
        clone.api_dialect = self.api_dialect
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
        """Rotate profile-backed credentials and rebuild the SDK client in place."""
        if self.keys is not None:
            return self._take_first_key()
        # Profile identity is authoritative; inline providers have no reload source.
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
        old_session = self._ws_session
        self._ws_session = None
        self._api_key = new_key
        old = self._replace_client()
        try:
            loop = asyncio.get_running_loop()
            if old_session is not None:
                loop.create_task(old_session.close())
            if old is not None:
                loop.create_task(old.close())
        except RuntimeError:
            # A temporary loop can corrupt anyio state, so defer cleanup to GC.
            pass
        logger.info(
            "OpenAIProvider credentials reloaded",
            provider=lookup_key,
        )
        return True

    def _use_key(self, secret: str) -> None:
        super()._use_key(secret)
        old, self._ws_session = self._ws_session, None
        if old is None:
            return
        try:
            asyncio.get_running_loop().create_task(old.close())
        except RuntimeError:
            # Without a loop the session goes with its last reference.
            pass

    def _ws_session_for_turn(self) -> ResponsesWSSession | None:
        """Return the WS session, or ``None`` when a turn is already in flight."""
        if self._ws_session is None:

            def _factory() -> Any:
                # Late-bound so credential reloads pick up the rebuilt client.
                return self._open_client().responses.connect(
                    max_retries=0,
                    **(self._prompt_cache_request_kwargs() if self._go_session else {}),
                    websocket_connection_options=ws_options.on_the_way(
                        self._ws_connection_options, self.base_url
                    ),
                )

            self._ws_session = ResponsesWSSession(_factory, **self._ws_session_options)
            self._ws_session.asks = self.base_url, self._api_key
        if self._ws_session.busy or self._ws_session.disabled:
            return None
        return self._ws_session

    def _prepare_messages(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Resolve local images, strip internal fields, and add eligible cache markers."""
        messages = only_kinds(messages, self._chat_plays())
        messages = resolve_message_image_urls(messages)
        messages = move_tool_result_recordings(messages)
        if self.api_dialect == "gemini":
            messages = restore_tool_call_extra(messages)
            messages = move_tool_result_images(messages)
        messages = restore_thinking(messages, self.base_url)
        messages = strip_internal_message_fields(messages)
        messages = strip_kt_extras(messages, cache_marks=self._takes_cache_marks())
        messages = normalize_stateful_assistant_fields(messages)
        if self.api_dialect != "anthropic":
            return messages
        if self.extra_body.get("disable_prompt_caching"):
            return messages
        return apply_anthropic_cache_markers(messages)

    def _takes_cache_marks(self) -> bool:
        """Whether the caller's own cache marks may be sent: the model is set to cache
        by marks, and this provider does not place them itself."""
        return (
            self.api_dialect != "anthropic"
            and bool(self.extra_body.get("cache_control"))
            and not self.extra_body.get("disable_prompt_caching")
        )

    def _request_messages(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Wire messages with inline images held to the request byte target; blocking."""
        body = {"messages": self._prepare_messages(messages)}
        return self._fit_request_sync(body, "openai")["messages"]

    def _sanitize_extra_body(self, extra: dict[str, Any]) -> dict[str, Any]:
        """Remove framework-only request knobs before provider submission."""
        knobs = ws_options.FRAMEWORK_KNOBS
        wire = {k: v for k, v in extra.items() if k not in knobs}
        return prepare_request_tools(wire)[0]

    def _prompt_cache_request_kwargs(self) -> dict[str, Any]:
        """Return provider-specific request fields for stable cache routing."""
        if self._go_session:
            return {
                "extra_headers": {
                    "User-Agent": f"KohakuTerrarium/{__version__}",
                    "x-opencode-session": self.prompt_cache_key or self._go_session,
                }
            }
        # Gemini's OpenAI-compatible endpoint rejects unknown request fields.
        if not self.prompt_cache_key or self.api_dialect == "gemini":
            return {}
        return {"prompt_cache_key": self.prompt_cache_key}

    async def learn_room(self) -> Served | None:
        if self._websocket_mode:
            return None
        served = await self._ask_room(self.base_url, self._api_key or "")
        if served is not None and not served.calls_tools:
            manners_of(self.base_url, self.config.model).traits.add(CALLS_IN_TEXT)
        return served

    @property
    def calls_in_text(self) -> bool:
        """Whether the service refused tools for this model, so KT puts them into the text."""
        return CALLS_IN_TEXT in manners_of(self.base_url, self.config.model).traits

    def _find_calls(self, request: dict[str, Any]) -> TextCalls | None:
        """What finds calls in the text of the answer to ``request``, where it may have some.

        A server on this network may take tools and not know how its model writes calls.
        """
        if not (tools := request.get("tools")):
            return None
        told = CALLS_IN_TEXT in manners_of(self.base_url, request["model"]).traits
        return TextCalls(tools, bare=told) if told or is_near(self.base_url) else None

    async def _ask(self, request: dict[str, Any]) -> Any:
        """Send ``request`` in the way its service takes it, once its model is loaded."""
        manners = manners_of(self.base_url, request["model"])
        loading = Loading()
        try:
            while True:
                known = manners.known
                try:
                    return await self._open_client().chat.completions.create(
                        **manners.shaped(request)
                    )
                except json.JSONDecodeError as exc:
                    raise unreadable(exc, self.base_url, self._api_key) from exc
                except Exception as exc:
                    if await loading.wait(exc):
                        continue
                    learnt = manners.learn(exc, request)
                    if manners.known == known:
                        raise
                    if manners.stream_only and not request.get("stream"):
                        raise
                    logger.warning(
                        "provider_manners_learnt",
                        model=request["model"],
                        learnt=learnt,
                        error=own_words(exc),
                    )
        finally:
            await loading.over()

    async def _stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[ToolSchema] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        """Stream chat completion with KT-side retry and overflow recovery."""
        current = deepcopy(messages) if self._websocket_mode else messages
        if self._websocket_mode:
            kwargs = deepcopy(kwargs)
            kwargs["_ws_recovery"] = WSRecovery(self._retry_policy)
        recovery = kwargs.get("_ws_recovery")
        attempt = 0
        overflow_state = OverflowRecoveryState()
        replay = ReplayFilter()
        try:
            while True:
                replay.begin_attempt()
                emitted = False
                try:
                    async with aclosing(
                        self._raw_stream_chat(current, tools=tools, **kwargs)
                    ) as stream:
                        async for chunk in stream:
                            emitted = emitted or bool(chunk)
                            if recovery is not None and chunk:
                                recovery.delivered = True
                            if text := replay.feed(chunk):
                                yield text
                    return
                except Exception as exc:
                    model = kwargs.get("model", self.config.model)
                    if declined := declined_by_error(exc, model):
                        raise declined from exc
                    if calls_begun(
                        repeats=recovery is None
                        and self._retry_policy.repeats(exc, attempt)
                    ):
                        raise
                    if recovery is not None and recovery.delivered:
                        raise
                    if (
                        self._websocket_mode
                        and not (emitted or self.sealed_refused)
                        and refuses_sealed(exc)
                    ):
                        self.sealed_refused = True
                        logger.warning(
                            "Reasoning of earlier answers refused; going on without it",
                            error=str(exc),
                        )
                        recovery = fresh_recovery(recovery, self._retry_policy)
                        kwargs["_ws_recovery"] = recovery
                        continue
                    cls = classify_openai_error(exc)
                    if not emitted and server_rejected(exc):
                        replacement = await self._recover_context(
                            cls, exc, current, overflow_state
                        )
                        if replacement is not None:
                            current = replacement
                            recovery = fresh_recovery(recovery, self._retry_policy)
                            if recovery is not None:
                                kwargs["_ws_recovery"] = recovery
                            continue
                    if recovery is not None and not recovery.has_budget:
                        raise
                    if isinstance(exc, ResponsesWSError) and (
                        exc.submitted or exc.mid_stream
                    ):
                        raise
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
                        if recovery is not None:
                            await recovery.status(
                                "waiting" if delay else "reconnecting"
                            )
                        else:
                            tell_again(attempt, self._retry_policy.max_retries)
                        await asyncio.sleep(delay)
                        continue
                    raise
        finally:
            if recovery is not None:
                await recovery.status(None)

    async def _raw_stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[ToolSchema] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        """Stream chat completion via the OpenAI SDK."""
        await self._client_ready()
        self._last_tool_calls = []
        self._last_assistant_extra_fields = {}

        recovery = kwargs.get("_ws_recovery")
        if self._websocket_mode and not (recovery and recovery.http):
            await asyncio.to_thread(proxy_for, self.base_url)
            session = self._ws_session_for_turn()
            if session is not None:
                try:
                    async with aclosing(
                        stream_ws_turn(self, session, messages, tools, kwargs)
                    ) as stream:
                        async for piece in stream:
                            yield piece
                    return
                except ResponsesWSError as exc:
                    if exc.mid_stream or exc.submitted:
                        raise
                    if not exc.oversize:
                        session.note_http_fallback()
                    logger.warning(
                        "Responses WebSocket turn unavailable, using HTTP",
                        error=str(exc),
                        oversize=exc.oversize,
                    )
        if recovery is not None:
            recovery.http = True
        # An HTTP turn advances the conversation past the WS-side cache.
        if self._ws_session is not None:
            self._ws_session.invalidate()

        # This API has no place for tools within the messages.
        added = [tool for message in messages for tool in added_schemas(message)]
        api_tools = [t.to_api_format() for t in (*(tools or ()), *added)]

        create_kwargs: dict[str, Any] = {
            "model": kwargs.get("model", self.config.model),
            "messages": await asyncio.to_thread(self._request_messages, messages),
            "stream": True,
            "stream_options": {"include_usage": True},
        }

        temp = kwargs.get("temperature", self.config.temperature)
        if temp is not None:
            create_kwargs["temperature"] = temp

        max_tok = kwargs.get("max_tokens", self.config.max_tokens)
        if max_tok is not None:
            create_kwargs["max_tokens"] = max_tok

        if "top_p" in kwargs:
            create_kwargs["top_p"] = kwargs["top_p"]
        if "stop" in kwargs:
            create_kwargs["stop"] = kwargs["stop"]
        if api_tools:
            create_kwargs["tools"] = api_tools

        merged_extra = {**self.extra_body}
        if "extra_body" in kwargs:
            merged_extra.update(kwargs["extra_body"])
        merged_extra = self._sanitize_extra_body(merged_extra)
        if merged_extra:
            create_kwargs["extra_body"] = merged_extra

        # Stable routing allows compatible backends to reuse cached prompt prefixes.
        create_kwargs.update(self._prompt_cache_request_kwargs())

        log_request_shape(
            "Starting streaming request",
            create_kwargs["model"],
            create_kwargs["messages"],
        )

        self._begin_usage()
        tool_call_stream = ToolCallAccumulator()
        pending_calls = tool_call_stream.calls
        progress = ToolCallProgress()
        outcome = ChatOutcome()
        segments = TurnSegmentsBuilder()
        reader = AnswerReader()
        reasoning_text = ""
        reasoning_details: list[Any] = []
        reasoning_extra: dict[str, Any] = {}
        reasoning_text_seen = False
        reasoning_details_seen = False

        if recovery is not None:
            recovery.record_submission()
        stream = await self._ask(create_kwargs)
        in_text = self._find_calls(create_kwargs)
        first, came = FirstWords(stream), False
        async with closed_after(stream):
            async for chunk in first.events(self.base_url, self._api_key):
                came = True
                if recovery is not None:
                    await recovery.status(None)
                if chunk.usage:
                    self._last_usage = extract_usage(chunk.usage)

                if not chunk.choices:
                    continue

                if usage := delta_field(chunk.choices[0], "usage"):
                    self._last_usage = extract_usage(usage)
                delta = chunk.choices[0].delta
                if delta is None:
                    continue
                outcome.consume(chunk.choices[0], delta)
                if delta_thinks(delta):
                    tell_sign(Sign.THINKS)

                if delta.tool_calls:
                    for position, tc_delta in enumerate(delta.tool_calls):
                        slot = tool_call_stream.append(
                            tc_delta, position, len(delta.tool_calls)
                        )
                        segments.append_tool_call_ref(pending_calls[slot]["id"], slot)
                        call = pending_calls[slot]
                        await progress.update(
                            slot,
                            call["name"],
                            len(call["arguments"]),
                            partial(call.get, "arguments"),
                        )

                # Stateful reasoning fields arrive through the SDK's untyped extra surface.
                if self.echo_reasoning:
                    if delta_field_present(delta, "reasoning_content"):
                        reasoning_text_seen = True
                    rc_piece = delta_field(delta, "reasoning_content")
                    if isinstance(rc_piece, str):
                        reasoning_text += rc_piece
                        segments.append_reasoning(rc_piece, source="reasoning_content")
                    if delta_field_present(delta, "reasoning_details"):
                        reasoning_details_seen = True
                    rd_piece = delta_field(delta, "reasoning_details")
                    if isinstance(rd_piece, list):
                        # Merge by identity so streamed fragments round-trip as one block.
                        for entry in rd_piece:
                            if isinstance(entry, dict):
                                merge_reasoning_detail_stream(reasoning_details, entry)
                                segments.append_reasoning(
                                    entry.get("text") or entry.get("thinking") or "",
                                    source="reasoning_details",
                                    key=f"{entry.get('index')}:{entry.get('type')}",
                                    signature=entry.get("signature"),
                                )
                    # Preserve the plain reasoning field independently of structured details.
                    if delta_field_present(delta, "reasoning"):
                        r_piece = delta_field(delta, "reasoning")
                        if isinstance(r_piece, str):
                            reasoning_extra["reasoning"] = (
                                reasoning_extra.get("reasoning", "") + r_piece
                            )
                            segments.append_reasoning(r_piece, source="reasoning")

                for thought, piece in reader.feed(delta.content):
                    if not thought and in_text is not None:
                        piece = in_text.feed(piece)
                        slot = len(pending_calls) + len(in_text.calls)
                        await progress.update(
                            slot, in_text.writing, in_text.size, in_text.written
                        )
                    if thought:
                        tell_sign(Sign.THINKS)
                        segments.append_reasoning(piece, source="content")
                    elif piece:
                        segments.append_text(piece)
                        yield piece

        for thought, piece in reader.rest():
            if not thought and in_text is not None:
                piece = in_text.feed(piece)
            if thought:
                segments.append_reasoning(piece, source="content")
            elif piece:
                segments.append_text(piece)
                yield piece
        if in_text is not None:
            if piece := in_text.rest():
                segments.append_text(piece)
                yield piece
            for call in in_text.calls:
                slot = len(pending_calls)
                pending_calls[slot] = call
                segments.append_tool_call_ref(call["id"], slot)
        if not came:
            first.check()
        self._answer_cut = outcome.cut
        outcome.ensure_usable(
            create_kwargs["model"],
            create_kwargs.get("max_tokens"),
            only_thought=reader.only_thinks and not pending_calls,
        )
        if pending_calls:
            segments.finalize_tool_call_refs(pending_calls)
            self._last_tool_calls = [
                tool_call_from_pending(call)
                for _, call in sorted(pending_calls.items())
            ]
            logger.debug(
                "Native tool calls received",
                count=len(self._last_tool_calls),
                tools=[tc.name for tc in self._last_tool_calls],
            )

        self._last_assistant_extra_fields = segments.inject_into(
            {
                **pack_reasoning_fields(
                    reasoning_text,
                    reasoning_details,
                    reasoning_extra,
                    include_text=reasoning_text_seen,
                    include_details=reasoning_details_seen,
                ),
                **(
                    kept_thinking(reader.parts, self.base_url)
                    if self.echo_reasoning
                    else {}
                ),
            }
        )
        if self._last_assistant_extra_fields:
            logger.debug(
                "Reasoning fields captured",
                has_content=bool(reasoning_text),
                details_count=len(reasoning_details),
            )

        tool_extra = collect_tool_call_extra(list(pending_calls.values()))
        if tool_extra:
            self._last_assistant_extra_fields = {
                **self._last_assistant_extra_fields,
                TOOL_CALL_EXTRA_KEY: tool_extra,
            }

        log_token_usage(self._last_usage)

    async def _complete_chat(
        self,
        messages: list[dict[str, Any]],
        **kwargs: Any,
    ) -> ChatResponse:
        """Non-streaming chat completion with retry plus overflow and content recovery."""
        current = messages
        attempt = 0
        overflow_state = OverflowRecoveryState()
        while True:
            try:
                return await self._raw_complete_chat(current, **kwargs)
            except Exception as exc:
                model = kwargs.get("model", self.config.model)
                if declined := declined_by_error(exc, model):
                    raise declined from exc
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
        """Non-streaming chat completion via the OpenAI SDK."""
        manners = manners_of(self.base_url, kwargs.get("model", self.config.model))
        if manners.stream_only:
            return await self._complete_in_pieces(messages, kwargs)
        await self._client_ready()
        self._last_tool_calls = []
        self._last_assistant_extra_fields = {}
        # A Chat Completions turn advances past the WS-side cache.
        if self._ws_session is not None:
            self._ws_session.invalidate()

        create_kwargs: dict[str, Any] = {
            "model": kwargs.get("model", self.config.model),
            "messages": await asyncio.to_thread(self._request_messages, messages),
        }

        temp = kwargs.get("temperature", self.config.temperature)
        if temp is not None:
            create_kwargs["temperature"] = temp

        max_tok = kwargs.get("max_tokens", self.config.max_tokens)
        if max_tok is not None:
            create_kwargs["max_tokens"] = max_tok

        merged_extra = {**self.extra_body}
        if "extra_body" in kwargs:
            merged_extra.update(kwargs["extra_body"])
        merged_extra = self._sanitize_extra_body(merged_extra)
        if merged_extra:
            create_kwargs["extra_body"] = merged_extra

        create_kwargs.update(self._prompt_cache_request_kwargs())

        log_request_shape(
            "Starting non-streaming request",
            create_kwargs["model"],
            create_kwargs["messages"],
        )

        try:
            response = await self._ask(create_kwargs)
        except Exception:
            if manners.stream_only:
                return await self._complete_in_pieces(messages, kwargs)
            raise
        ensure_answered(response)
        if response.usage:
            self._last_usage = extract_usage(response.usage)
        choice = response.choices[0]
        message = choice.message
        outcome = ChatOutcome()
        outcome.consume(choice, message)
        reader = AnswerReader()
        pieces = [*reader.feed(message.content), *reader.rest()]
        self._answer_cut = outcome.cut
        outcome.ensure_usable(
            create_kwargs["model"],
            create_kwargs.get("max_tokens"),
            only_thought=reader.only_thinks and not message.tool_calls,
        )

        tool_extra = collect_tool_call_extra(
            [
                {"id": tc.id, "extra_content": tool_call_extra(tc)}
                for tc in message.tool_calls or []
            ]
        )
        if message.tool_calls:
            self._last_tool_calls = tool_calls_from_message(message.tool_calls)
            logger.debug(
                "Native tool calls received (non-streaming)",
                count=len(self._last_tool_calls),
                tools=[tc.name for tc in self._last_tool_calls],
            )

        if self.echo_reasoning:
            rc = delta_field(message, "reasoning_content")
            rd = delta_field(message, "reasoning_details")
            r = delta_field(message, "reasoning")
            extras = {}
            if delta_field_present(message, "reasoning_content") and isinstance(
                rc, str
            ):
                extras["reasoning_content"] = rc
            if delta_field_present(message, "reasoning_details") and isinstance(
                rd, list
            ):
                extras["reasoning_details"] = rd
            if delta_field_present(message, "reasoning") and isinstance(r, str):
                extras["reasoning"] = r
            extras |= kept_thinking(reader.parts, self.base_url)
            if extras:
                self._last_assistant_extra_fields = extras
            segments = TurnSegmentsBuilder()
            if isinstance(rc, str) and rc:
                segments.append_reasoning(rc, source="reasoning_content")
            for entry in rd or []:
                if isinstance(entry, dict):
                    segments.append_reasoning(
                        entry.get("text") or entry.get("thinking") or "",
                        source="reasoning_details",
                        key=f"{entry.get('index')}:{entry.get('type')}",
                        signature=entry.get("signature"),
                    )
            if isinstance(r, str) and r:
                segments.append_reasoning(r, source="reasoning")
            for thought, piece in pieces:
                if thought:
                    segments.append_reasoning(piece, source="content")
                else:
                    segments.append_text(piece)
            for tc in self._last_tool_calls:
                segments.append_tool_call_ref(tc.id)
            self._last_assistant_extra_fields = segments.inject_into(
                self._last_assistant_extra_fields
            )
        if tool_extra:
            self._last_assistant_extra_fields = {
                **self._last_assistant_extra_fields,
                TOOL_CALL_EXTRA_KEY: tool_extra,
            }

        if response.usage:
            logger.debug(
                "Request completed",
                tokens_in=self._last_usage.get("prompt_tokens"),
                tokens_out=self._last_usage.get("completion_tokens"),
            )

        return ChatResponse(
            content="".join(piece for thought, piece in pieces if not thought),
            finish_reason=choice.finish_reason or "unknown",
            usage=self._last_usage,
            model=response.model,
        )

    async def _complete_in_pieces(
        self, messages: list[dict[str, Any]], kwargs: dict[str, Any]
    ) -> ChatResponse:
        """A whole answer from a service that sends only streams."""
        pieces = [piece async for piece in self._raw_stream_chat(messages, **kwargs)]
        return ChatResponse(
            content="".join(pieces),
            finish_reason="stop",
            usage=self._last_usage,
            model=kwargs.get("model", self.config.model),
        )

    async def __aenter__(self) -> "OpenAIProvider":
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.close()
