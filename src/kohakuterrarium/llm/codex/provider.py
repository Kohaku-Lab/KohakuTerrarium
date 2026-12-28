"""Provide Responses API access through Codex OAuth or an explicit API key."""

import asyncio
import hashlib
import importlib
import importlib.util
import inspect
import logging
from contextlib import aclosing, suppress
from copy import deepcopy
from typing import Any, AsyncIterator


from kohakuterrarium.errors import (
    LLMNotConfiguredError,
    ResponseStreamError,
    UnusableResponseError,
)
from kohakuterrarium.launcher.outside.proxies import proxy_for
from kohakuterrarium.llm.responses import ws_options
from kohakuterrarium.llm.base import (
    BaseLLMProvider,
    ChatResponse,
    LLMConfig,
    NativeToolCall,
    OverflowRecoveryState,
    ToolSchema,
)
from kohakuterrarium.llm.cache_lifetime import openai_lifetime, openai_promise
from kohakuterrarium.llm.client_slot import import_sdk, sdk_imported
from kohakuterrarium.llm.codex.auth import (
    CodexTokens,
    LoginExpiredError,
    LoginServiceError,
    refresh_tokens,
    renewal_fault,
)
from kohakuterrarium.llm.codex.effort import wire_effort
from kohakuterrarium.llm.codex.format import (
    extract_instructions,
    fix_tool_call_pairing,
    to_responses_input,
)
from kohakuterrarium.llm.codex.image.budget import (
    CODEX_BASE_URL,
    global_image_count,
    limit_codex_images,
    reported_image_limit,
)
from kohakuterrarium.llm.codex.rate_limits import (
    capture_rate_limit_headers as _capture_rate_limit_headers,
)
from kohakuterrarium.llm.codex.stream import process_codex_event, stream_codex_ws_turn
from kohakuterrarium.llm.codex.ws import CodexWSMixin
from kohakuterrarium.llm.media.played import SOUND
from kohakuterrarium.llm.profiles.login_consent import unread_hint
from kohakuterrarium.llm.responses.messages import host_takes_phases
from kohakuterrarium.llm.responses.models import model_caches_only_input
from kohakuterrarium.llm.responses.outcome import ResponsesOutcome
from kohakuterrarium.llm.responses.progress import ResponsesCallProgress
from kohakuterrarium.llm.responses.reasoning import ResponsesReasoningCollector
from kohakuterrarium.llm.responses.sealed import INCLUDE_SEALED, refuses_sealed
from kohakuterrarium.llm.recovery.errors import (
    ErrorClass,
    RetryPolicy,
    backoff_delay,
    classify_openai_error,
    complaint_of,
)
from kohakuterrarium.llm.recovery.outcome import declined_by_error
from kohakuterrarium.llm.responses.ws import ResponsesWSError, ResponsesWSSession
from kohakuterrarium.llm.stream.calls import calls_begun
from kohakuterrarium.llm.stream.foreign import FirstWords
from kohakuterrarium.llm.stream.replay import ReplayFilter
from kohakuterrarium.llm.stream.signs import sign_hooks, tell_again
from kohakuterrarium.llm.responses.ws_recovery import (
    STATUS_EVENTS,
    WSRecovery,
    fresh_recovery,
    left_unread,
    server_rejected,
)
from kohakuterrarium.llm.responses.tools import function_tool, prepare_request_tools
from kohakuterrarium.llm.tools.request_replay import tool_request_replay
from kohakuterrarium.utils.config_dir import to_run
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.outside.clients import async_client

logger = get_logger(__name__)

httpx = deferred_module("httpx")
AsyncOpenAI = None
HAS_OPENAI = importlib.util.find_spec("openai") is not None


def _sign_in_hint() -> str:
    command = to_run("kt login codex", "'")
    return f"Sign in with {command} or in the web UI's settings."


class CodexOAuthProvider(CodexWSMixin, BaseLLMProvider):
    """Stream Codex Responses API output with tools, retries, and token refresh."""

    # Native-tool compatibility key; image generation is enabled unless opted out.
    provider_name = "codex"
    provider_native_tools = frozenset({"image_gen"})
    plays = frozenset({SOUND})

    def __init__(
        self,
        model: str = "gpt-6.2-sol",
        *,
        reasoning_effort: str = "medium",
        service_tier: str | None = None,
        timeout: float = 300.0,
        max_retries: int = 2,
        retry_policy: RetryPolicy | dict[str, Any] | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        extra_body: dict[str, Any] | None = None,
        websocket_mode: bool | None = None,
        output_limit: int | None = None,
    ):
        super().__init__(LLMConfig(model=model, retry_policy=retry_policy))
        self.model = model
        self.reasoning_effort = wire_effort(reasoning_effort)
        if self.reasoning_effort != reasoning_effort:
            logger.warning(
                "Codex client mode is not a reasoning effort; using another",
                configured=reasoning_effort,
                sent=self.reasoning_effort or "model default",
            )
        self.service_tier = service_tier  # Optional Responses API service tier.
        # The most tokens of an answer that a person set; the ChatGPT login takes none.
        self.output_limit = output_limit
        self.timeout = timeout
        self.max_retries = max_retries
        self._retry_policy = RetryPolicy.from_value(retry_policy)
        self._api_key = api_key
        self._base_url = base_url
        self._address = base_url or CODEX_BASE_URL
        self._request_image_limit: int | None = None
        self.extra_body = dict(extra_body or {})
        self._ws_connection_options = ws_options.build_websocket_connection_options(
            self.extra_body.get("websocket_connection_options"), timeout=timeout
        )
        self._ws_session_options = ws_options.build_ws_session_options(self.extra_body)
        self._request_max_bytes = ws_options.request_max_bytes(self.extra_body)
        if websocket_mode is None:
            websocket_mode = bool(self.extra_body.get("websocket_mode"))
        self._websocket_mode = bool(websocket_mode)
        self._ws_session: ResponsesWSSession | None = None
        self._tokens: CodexTokens | None = None
        self._token_lock = asyncio.Lock()
        self._client: Any = None  # AsyncOpenAI
        self._last_tool_calls: list[NativeToolCall] = []
        self._last_usage: dict[str, int] = {}
        self._last_assistant_parts: list[Any] = []
        self._last_assistant_extra_fields: dict[str, Any] = {}
        self._reasoning = ResponsesReasoningCollector()
        self._outcome = ResponsesOutcome()
        self.sealed_refused = False
        self.prompt_cache_key: str | None = None

    @property
    def image_endpoint(self) -> tuple[str | None, str | None]:
        """``(base_url, api_key)`` for image requests; both ``None`` on the ChatGPT login."""
        return self._base_url, self._api_key

    @property
    def unsent_output_limit(self) -> int | None:
        """The ``output_limit`` that has no effect, as no key is used; None without one."""
        return None if self._api_key else self.output_limit

    def stop_retrying(self) -> None:
        super().stop_retrying()
        self.max_retries = 0
        if self._client is not None:
            self._client = self._client.with_options(max_retries=0)

    def check_credentials(self) -> None:
        """Raise :class:`LLMNotConfiguredError` when nobody is signed in."""
        if not self._api_key and CodexTokens.load() is None:
            raise LLMNotConfiguredError(
                f"Not signed in to Codex. {_sign_in_hint()}{unread_hint('codex')}"
            )

    async def ensure_authenticated(self) -> None:
        """Build the client from an API key or a valid OAuth token set.

        Raises:
            LLMNotConfiguredError: Nobody is signed in, or the sign-in ran out
                and is refused. Only an explicit login signs in.
            LoginServiceError: The server that renews it does not answer.
        """
        if self._api_key:
            self._rebuild_client()
            return

        self.check_credentials()
        self._tokens = CodexTokens.load()

        if self._tokens and self._tokens.is_expired():
            try:
                self._tokens = await refresh_tokens(self._tokens)
            except Exception as e:
                logger.warning("Token refresh failed", error=str(e))
                self._tokens = None
                if isinstance(e, LLMNotConfiguredError):
                    raise
                raise renewal_fault(e) from e

        self._rebuild_client()

    @property
    def client_prepared(self) -> bool:
        """Whether the SDK is imported; the client needs a sign-in and is made later."""
        return sdk_imported("openai")

    def prepare_client(self) -> None:
        """Import the SDK the first request needs (requires blocking)."""
        import_sdk("openai")

    async def _sdk_ready(self) -> None:
        """Have the SDK imported without holding up the event loop."""
        if HAS_OPENAI and not self.client_prepared:
            await asyncio.to_thread(self.prepare_client)

    def _rebuild_client(self) -> None:
        """Recreate the SDK client and attach passive rate-limit capture."""
        if not HAS_OPENAI:
            raise ImportError("openai not installed. Install with: pip install openai")
        # Explicit credentials must take precedence over cached OAuth state.
        key = self._api_key or (self._tokens.access_token if self._tokens else None)
        if not key:
            return
        try:
            client_class = AsyncOpenAI or importlib.import_module("openai").AsyncOpenAI
        except ImportError as exc:
            raise ImportError(
                "openai not installed. Install with: pip install openai"
            ) from exc

        # A response hook keeps rate-limit capture identical across request modes.
        http_client = async_client(
            event_hooks=sign_hooks(response=[_capture_rate_limit_headers]),
            timeout=self.timeout,
        )
        # The SDK would ask a key that is refused again before the next one gets its turn.
        several = self.keys is not None and self.keys.matters
        self._client = client_class(
            api_key=key,
            base_url=self._address,
            timeout=self.timeout,
            max_retries=0 if several else self.max_retries,
            http_client=http_client,
        )
        self._borrowed_client = False

    def _use_key(self, secret: str) -> None:
        """Send the next requests with ``secret``, each key by a client of its own."""
        clients = self.keys.clients
        if self._client is not None:
            clients.setdefault(self._api_key, self._client)
        self._api_key = secret
        client = clients.get(secret)
        self._client = None if client is None or client.is_closed() else client
        if (old := self._ws_session) is not None:
            self._ws_session = None
            with suppress(RuntimeError):  # Without a loop nothing is open any more.
                asyncio.get_running_loop().create_task(old.close())

    def _rebuild_client_of_key(self) -> None:
        """A client for the present key, which all that share the keys use and the first
        of them closes."""
        borrowed = self._borrowed_client
        self._rebuild_client()
        if self.keys is not None:
            self.keys.clients[self._api_key] = self._client
            self._borrowed_client = borrowed

    async def _ensure_valid_token(self) -> None:
        """Adopt a newer on-disk login or refresh the expired access token."""
        await self._sdk_ready()
        if self._api_key:
            await self._key_ready()
            if not self._client:
                self._rebuild_client_of_key()
            return
        async with self._token_lock:
            if not self._tokens:
                await self.ensure_authenticated()
                await self._reset_ws_session()
                return
            if not self._tokens.is_expired():
                return
            reloaded = CodexTokens.load()
            if reloaded is not None and not reloaded.is_expired():
                self._tokens = reloaded
            else:
                try:
                    self._tokens = await refresh_tokens(self._tokens)
                except Exception as exc:
                    reloaded = CodexTokens.load()
                    if reloaded is None or reloaded.is_expired():
                        if isinstance(exc, LLMNotConfiguredError):
                            raise
                        raise renewal_fault(exc) from exc
                    self._tokens = reloaded
            await self._reset_ws_session()
            self._rebuild_client()

    @staticmethod
    def _is_unauthorized_error(exc: BaseException) -> bool:
        """Return whether the server rejected the cached access token."""
        return getattr(exc, "status_code", None) == 401

    async def _recover_unauthorized(self) -> bool:
        """Reload or refresh credentials after a server 401, then rebuild the client."""
        async with self._token_lock:
            if self._tokens is None:
                return False
            previous_access = self._tokens.access_token
            reloaded = CodexTokens.load()
            if reloaded is not None:
                self._tokens = reloaded
            if (
                self._tokens.is_expired()
                or self._tokens.access_token == previous_access
            ):
                try:
                    self._tokens = await refresh_tokens(self._tokens)
                except Exception as exc:
                    logger.warning("Token refresh failed", error=str(exc))
                    recovered = CodexTokens.load()
                    if recovered is None or recovered.access_token == previous_access:
                        fault = renewal_fault(exc)
                        if isinstance(fault, (LoginServiceError, LoginExpiredError)):
                            raise fault from exc
                        return False
                    self._tokens = recovered
            if self._tokens.access_token == previous_access:
                return False
            await self._reset_ws_session()
            self._rebuild_client()
            return True

    @property
    def last_tool_calls(self) -> list[NativeToolCall]:
        return self._last_tool_calls

    @property
    def last_assistant_content_parts(self) -> list[Any] | None:
        """Return generated images and other structured parts from the last turn."""
        return self._last_assistant_parts or None

    def with_model(self, name: str) -> "CodexOAuthProvider":
        """Return a sibling Codex provider preserving tokens/client."""
        if not name or name == self.model:
            return self
        clone = CodexOAuthProvider(
            model=name,
            reasoning_effort=self.reasoning_effort,
            service_tier=self.service_tier,
            timeout=self.timeout,
            max_retries=self.max_retries,
            retry_policy=self._retry_policy,
            api_key=self._api_key,
            base_url=self._base_url,
            extra_body={
                **self.extra_body,
                "websocket_connection_options": self._ws_connection_options,
            },
            websocket_mode=self._websocket_mode,
            output_limit=self.output_limit,
        )
        clone.keys = self.keys
        clone._tokens = self._tokens
        clone._request_image_limit = self._request_image_limit
        clone.sealed_refused = self.sealed_refused
        self.share_request_ceiling(clone)
        clone.extra_body = dict(self.extra_body)
        clone._token_lock = self._token_lock
        clone._client = self._client
        clone._retry_policy = self._retry_policy
        clone._emergency_drop_callbacks = list(self._emergency_drop_callbacks)
        clone.prompt_cache_key = self.prompt_cache_key
        clone._profile_max_context = getattr(self, "_profile_max_context", None)
        return clone

    _to_responses_input = staticmethod(to_responses_input)
    _fix_tool_call_pairing = staticmethod(fix_tool_call_pairing)

    async def _stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[ToolSchema] | None = None,
        provider_native_tools: list[Any] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        """Stream with classified retries plus overflow and content recovery."""
        current = deepcopy(messages) if self._websocket_mode else messages
        if self._websocket_mode:
            kwargs = deepcopy(kwargs)
            kwargs["_ws_recovery"] = WSRecovery(self._retry_policy)
        recovery = kwargs.get("_ws_recovery")
        attempt = 0
        auth_retry = False
        image_retry = False
        overflow_state = OverflowRecoveryState()
        replay = ReplayFilter()
        try:
            while True:
                emitted = False
                replay.begin_attempt()
                try:
                    async with aclosing(
                        self._raw_stream_chat(
                            current,
                            tools=tools,
                            provider_native_tools=provider_native_tools,
                            **kwargs,
                        )
                    ) as stream:
                        async for chunk in stream:
                            emitted = True
                            if recovery is not None and chunk:
                                recovery.delivered = True
                            if text := replay.feed(chunk):
                                yield text
                    return
                except Exception as exc:
                    if isinstance(exc, UnusableResponseError):
                        raise
                    if declined := declined_by_error(exc, self.model):
                        raise declined from exc
                    if calls_begun(
                        repeats=recovery is None
                        and self._retry_policy.repeats(exc, attempt)
                    ):
                        raise
                    if not emitted and self._leaves_out_refused(exc):
                        recovery = fresh_recovery(recovery, self._retry_policy)
                        if recovery is not None:
                            kwargs["_ws_recovery"] = recovery
                        continue
                    refused = isinstance(exc, ResponseStreamError)
                    if refused and not exc.context_overflow:
                        raise
                    limit = reported_image_limit(exc, self._request_image_limit)
                    if (
                        limit is not None
                        and not image_retry
                        and not emitted
                        and not (recovery is not None and recovery.delivered)
                    ):
                        self._request_image_limit = limit
                        image_retry = True
                        if recovery is None or recovery.has_budget:
                            if self._ws_session is not None:
                                self._ws_session.invalidate()
                            continue
                    if recovery is not None and recovery.delivered:
                        raise
                    cls = ErrorClass.OVERFLOW if refused else classify_openai_error(exc)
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
                        not auth_retry
                        and not emitted
                        and not self._api_key
                        and self._is_unauthorized_error(exc)
                    ):
                        auth_retry = True
                        if await self._recover_unauthorized():
                            logger.warning(
                                "Codex credential rejected; retrying with refreshed token",
                                error_class=cls.value,
                            )
                            continue
                    if (
                        cls in self._retry_policy.retry_classes
                        and attempt < self._retry_policy.max_retries
                    ):
                        attempt += 1
                        delay = backoff_delay(attempt, self._retry_policy)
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

    def _leaves_out_refused(self, exc: Exception) -> bool:
        """Leave out of all requests what the service refuses in ``exc``, if KT can."""
        if not self.sealed_refused and refuses_sealed(exc):
            self.sealed_refused = True
            what = "Reasoning of earlier answers"
        elif (
            self._sent_output_limit()
            and server_rejected(exc)
            and "max_output_tokens" in complaint_of(exc)
        ):
            self.output_limit = None
            what = "The output limit"
        else:
            return False
        logger.warning(f"{what} refused; going on without it", error=str(exc))
        return True

    async def _raw_stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[ToolSchema] | None = None,
        provider_native_tools: list[Any] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        """Perform one streaming request without retry orchestration."""
        self._last_tool_calls = []
        self._begin_usage()
        self._last_assistant_parts = []
        self._last_assistant_extra_fields = {}
        self._reasoning = ResponsesReasoningCollector()
        self._outcome = ResponsesOutcome()
        await self._ensure_valid_token()

        if not self._client:
            self._rebuild_client()

        system_text, input_messages = extract_instructions(messages)
        instr_text = system_text or "You are a helpful assistant."
        instructions = {"instructions": instr_text}
        # The subscription's own server always gets the prompt as instructions.
        if self._api_key and model_caches_only_input(self.model):
            instructions, input_messages = {}, messages

        requested = await asyncio.to_thread(global_image_count)
        image_limit = min(requested, self._request_image_limit or requested)
        phases = not self._api_key or host_takes_phases(self._base_url)
        sealed = phases and not self.sealed_refused
        echo_options = dict(
            model=self.model,
            extra_body=deepcopy(self.extra_body),
            phases=phases,
            sealed=sealed,
        )
        api_input = await asyncio.to_thread(
            to_responses_input,
            limit_codex_images(input_messages, image_limit),
            model=self.model,
            replay_reasoning=self.extra_body.get("responses_reasoning_replay"),
            phases=phases,
            sealed=sealed,
        )
        api_input = (await self._fit_request({"input": api_input}, "codex"))["input"]

        # Function tools precede provider-native tools in the outbound list.
        api_tools: list[dict[str, Any]] | None = None
        if tools:
            api_tools = [function_tool(t) for t in tools]

        if provider_native_tools:
            for native in provider_native_tools:
                spec = self.translate_provider_native_tool(native)
                if spec is None:
                    continue
                spec = {**spec, "request_replay": tool_request_replay(native)}
                api_tools = (api_tools or []) + [spec]

        if logger.isEnabledFor(logging.DEBUG):
            logger.debug(
                "Codex API request",
                model=self.model,
                input_items=len(api_input),
                input_types=[item.get("type", "message") for item in api_input[:10]],
            )

        extra_params: dict[str, Any] = {}
        reasoning = self._merged_reasoning()
        if reasoning:
            extra_params["reasoning"] = reasoning
        if self.service_tier:
            extra_params["service_tier"] = self.service_tier
        if limit := self._sent_output_limit():
            extra_params["max_output_tokens"] = limit
        wire_extra = self._wire_extra_body()

        # Stable routing improves prompt-cache reuse; the prompt hash is the fallback.
        cache_key = (
            self.prompt_cache_key
            or hashlib.sha256(instr_text.encode()).hexdigest()[:32]
        )
        # Third-party Responses endpoints may reject Codex's internal session header.
        session_headers = {} if self._api_key else {"session_id": cache_key}

        collected_tool_calls: list[NativeToolCall] = []

        recovery = kwargs.get("_ws_recovery")
        if self._websocket_mode and not (recovery and recovery.http):
            await asyncio.to_thread(proxy_for, self._address)
            session = self._ws_session_for_turn(session_headers)
            if session is not None:
                base_event: dict[str, Any] = {
                    "model": self.model,
                    **instructions,
                    "store": False,
                    "prompt_cache_key": cache_key,
                    **extra_params,
                    **wire_extra,
                }
                if api_tools:
                    base_event["tools"] = api_tools
                try:
                    async with aclosing(
                        stream_codex_ws_turn(
                            self,
                            session,
                            base_event,
                            api_input,
                            echo_options,
                            kwargs.get("_ws_recovery")
                            or WSRecovery(self._retry_policy),
                        )
                    ) as stream:
                        async for piece in stream:
                            yield piece
                    return
                except ResponsesWSError as exc:
                    # Another server than that of Codex may take the socket and close
                    # it or send junk; it is asked over HTTP from then on.
                    unspoken = (
                        bool(self._base_url)
                        and not session.has_answered
                        and left_unread(exc)
                    )
                    if (exc.mid_stream or exc.submitted) and not unspoken:
                        raise
                    if not exc.oversize:
                        session.note_http_fallback(for_good=unspoken)
                    logger.warning(
                        "Codex WebSocket turn unavailable, using HTTP",
                        error=str(exc),
                        oversize=exc.oversize,
                    )
        if recovery is not None:
            recovery.http = True
        # An HTTP turn advances the conversation past the WS-side cache.
        if self._ws_session is not None:
            self._ws_session.invalidate()

        if session_headers:
            extra_params["extra_headers"] = session_headers
        if wire_extra:
            extra_params["extra_body"] = prepare_request_tools(wire_extra)[0]
        api_tools = prepare_request_tools({"tools": api_tools})[0]["tools"]
        if api_tools:
            extra_params["tools"] = api_tools

        client = self._client
        if recovery is not None:
            recovery.record_submission()
            client = client.with_options(max_retries=0)
        try:
            stream = await client.responses.create(
                model=self.model,
                **instructions,
                # Keep parallel calls together with their matching outputs.
                input=fix_tool_call_pairing(api_input),
                store=False,
                stream=True,
                prompt_cache_key=cache_key,
                **extra_params,
            )
        except Exception as e:
            logger.error("Codex API request failed", error=str(e))
            raise

        came = output_started = False
        progress = ResponsesCallProgress()
        first, key = FirstWords(stream), self._api_key or self._access_token()
        try:
            async for event in first.events(self._address, key):
                came = True
                if recovery is not None:
                    await recovery.status(None)
                await progress.consume(event)
                piece = process_codex_event(
                    self,
                    event,
                    collected_tool_calls,
                    validate_outcome=True,
                    output_started=output_started,
                )
                if getattr(event, "type", "") not in STATUS_EVENTS:
                    output_started = True
                if piece is not None:
                    yield piece
                if getattr(event, "type", "") == "response.completed":
                    break
            else:
                if not came and first.text and not first.text.startswith("data:"):
                    first.check()
                raise ResponseStreamError()
        except (httpx.TransportError, TimeoutError) as exc:
            raise ResponseStreamError() from exc
        finally:
            # The response outcome is authoritative; cleanup is diagnostic.
            try:
                close = getattr(stream, "aclose", None) or getattr(
                    stream, "close", None
                )
                if close is not None:
                    result = close()
                    if inspect.isawaitable(result):
                        await result
            except (Exception, asyncio.CancelledError) as exc:
                logger.warning(
                    "Codex response stream cleanup failed after a primary outcome",
                    error=str(exc),
                    exc_info=True,
                )

        self._last_assistant_extra_fields = self._reasoning.fields()
        self._last_tool_calls = collected_tool_calls

    async def _complete_chat(
        self, messages: list[dict[str, Any]], **kwargs: Any
    ) -> ChatResponse:
        """Collect the streaming implementation into one complete response."""
        parts: list[str] = []
        async for chunk in self._stream_chat(messages, **kwargs):
            parts.append(chunk)
        return ChatResponse(
            content="".join(parts),
            finish_reason="stop",
            usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            model=self.model,
        )

    def _access_token(self) -> str | None:
        return self._tokens.access_token if self._tokens is not None else None

    def _merged_reasoning(self) -> dict[str, Any]:
        """Combine the effort field with reasoning overrides from extra_body."""
        reasoning: dict[str, Any] = {}
        if self.reasoning_effort and self.reasoning_effort != "none":
            reasoning["effort"] = self.reasoning_effort
        override = self.extra_body.get("reasoning")
        if isinstance(override, dict):
            reasoning.update(override)
        return reasoning

    def _sent_output_limit(self) -> int | None:
        """The ``output_limit`` of a request; one in ``extra_body`` goes before it."""
        if not self._api_key or "max_output_tokens" in self.extra_body:
            return None
        return self.output_limit

    def cache_lifetime(self) -> float:
        return openai_lifetime(self.model, self.extra_body)

    def cache_promise(self) -> float | None:
        # Nothing is said about the cache of the ChatGPT login.
        if not self._api_key or "api.openai.com" not in self._address.lower():
            return None
        return openai_promise(self.model, self.extra_body)

    def _wire_extra_body(self) -> dict[str, Any]:
        """Return extra_body wire fields (framework knobs and reasoning removed)."""
        knobs = ws_options.FRAMEWORK_KNOBS | {"reasoning"}
        wire = {k: v for k, v in self.extra_body.items() if k not in knobs}
        if not self._api_key:
            include = list(wire.get("include") or [])
            wire["include"] = list(dict.fromkeys([*include, INCLUDE_SEALED]))
        return wire

    def _process_stream_event(
        self,
        event: Any,
        collected_tool_calls: list[NativeToolCall],
        image_parts: list | None = None,
    ) -> str | None:
        """Fold one HTTP or WebSocket event into the current attempt."""
        return process_codex_event(self, event, collected_tool_calls, image_parts)
