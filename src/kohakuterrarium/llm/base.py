"""
Define the provider protocol, shared response types, and base implementation.
"""

import asyncio
import copy
import json
import time
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Callable, Protocol, runtime_checkable

from kohakuterrarium.llm.cache_lifetime import UNSTATED
from kohakuterrarium.llm.endpoint import is_near
from kohakuterrarium.llm.message import ADDED_TOOLS_KEY, Message
from kohakuterrarium.llm.recovery.added_tools import (
    AddedToolsRefused,
    has_refused,
    may_refuse_added_tools,
    remember_refusal,
)
from kohakuterrarium.llm.recovery.context_repair import (
    CONTENT_REPAIR_LADDER,
    ContextRepair,
)
from kohakuterrarium.llm.recovery.errors import (
    LONGEST_RETRY_S,
    ErrorClass,
    RetryPolicy,
    complaint_of,
    drop_last_tool_round,
    hide_secret,
    own_words,
    told_room,
)
from kohakuterrarium.llm.recovery.recordings import (
    refusal_of,
    refused_by,
    remember_refused,
)
from kohakuterrarium.llm.recovery.request_budget import (
    MAX_REQUEST_SHRINKS,
    RequestCeiling,
    RequestMeasure,
    effective_target,
    fit_request,
)
from kohakuterrarium.llm.room import room_of
from kohakuterrarium.llm.scripted_model import refuse_real_provider
from kohakuterrarium.llm.served import Served, ask_server
from kohakuterrarium.llm.stream.calls import has_begun_calls
from kohakuterrarium.llm.stream.closing import closed_after
from kohakuterrarium.llm.stream.signs import tell_again
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class LLMConfig:
    """Provider-independent generation settings and provider-specific extras."""

    model: str
    temperature: float = 0.7
    max_tokens: int | None = None
    top_p: float = 1.0
    stop: list[str] | None = None
    extra: dict[str, Any] | None = None
    retry_policy: RetryPolicy | dict[str, Any] | None = None


@dataclass
class ChatChunk:
    """Text and metadata emitted by one streaming response chunk."""

    content: str = ""
    finish_reason: str | None = None
    usage: dict[str, int] | None = None


@dataclass
class ChatResponse:
    """Complete non-streaming response with usage and model metadata."""

    content: str
    finish_reason: str
    usage: dict[str, int]
    model: str


@dataclass
class ToolSchema:
    """OpenAI-compatible native function schema."""

    name: str
    description: str
    parameters: dict[str, Any] = field(
        default_factory=lambda: {
            "type": "object",
            "properties": {},
        }
    )

    def to_api_format(self) -> dict[str, Any]:
        """Convert to OpenAI API tools format."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


def added_schemas(message: dict[str, Any]) -> list[ToolSchema]:
    """The tools that one request message brings."""
    return [ToolSchema(**tool) for tool in message.get(ADDED_TOOLS_KEY) or ()]


@dataclass
class NativeToolCall:
    """Native tool call returned by a provider API."""

    id: str
    name: str
    arguments: str  # Providers return arguments as encoded JSON.

    def parsed_arguments(self) -> dict[str, Any]:
        """Parse the JSON arguments string."""
        try:
            return json.loads(self.arguments)
        except json.JSONDecodeError:
            logger.warning(
                "Failed to parse tool call arguments",
                tool_call_id=self.id,
                tool_name=self.name,
            )
            return {"_raw": self.arguments}


@runtime_checkable
class LLMProvider(Protocol):
    """OpenAI-oriented interface implemented by every LLM provider."""

    @property
    def last_tool_calls(self) -> list[NativeToolCall]:
        """
        Tool calls from the last streaming response (native mode only).

        Only populated after a chat() call with tools provided.
        """
        ...

    async def chat(
        self,
        messages: list[Message] | list[dict[str, Any]],
        *,
        stream: bool = True,
        tools: list[ToolSchema] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        """Yield response text, streaming when requested and recording native calls."""
        ...

    async def chat_complete(
        self,
        messages: list[Message] | list[dict[str, Any]],
        **kwargs: Any,
    ) -> ChatResponse:
        """Return a complete response for the supplied conversation."""
        ...

    async def close(self) -> None:
        """Release provider-owned resources at shutdown."""
        ...

    def reload_credentials(self) -> bool:
        """Re-resolve API credentials + rebuild the SDK client.

        Returns ``True`` when the credential rotated. See
        :meth:`BaseLLMProvider.reload_credentials` for the default
        (no-op) implementation.
        """
        ...


def fork_llm(llm: "LLMProvider", *, same_cache: bool = False) -> "LLMProvider":
    """Give a new conversation its own provider sibling when the provider can fork.

    A fork shares credentials and the HTTP client but owns its transport
    session and per-turn state, so it never contends with its origin. With
    ``same_cache`` its requests go where those of ``llm`` are cached.
    """
    fork = getattr(llm, "fork", None)
    if not callable(fork):
        return llm
    sibling = fork()
    if same_cache and callable(keep := getattr(sibling, "keep_cache_route", None)):
        keep(llm)
    return sibling


@dataclass
class OverflowRecoveryState:
    """Track the bounded stages of overflow, oversize and content recovery for one request."""

    rescue_attempted: bool = False
    drop_attempted: bool = False
    content_stage: int = 0
    shrinks: int = 0
    key_waits: int = 0
    refused_bytes: int | None = None


# Per-conversation attributes a fork starts empty instead of sharing.
_FORK_FRESH_STATE: dict[str, Callable[[], Any]] = {
    "_last_tool_calls": list,
    "_last_usage": dict,
    "lost_usage": tuple,
    "_answer_cut": bool,
    "_last_assistant_parts": list,
    "_last_assistant_extra_fields": dict,
    "_emergency_drop_callbacks": list,
    "_context_repair_callbacks": list,
    "_last_request_measure": lambda: None,
    "_key_callbacks": list,
    "_tried_keys": set,
}


class _ConfiguredModel:
    """``provider.model``: the model of its configuration until it sets its own."""

    def __get__(self, provider: Any, owner: type | None = None) -> Any:
        return self if provider is None else provider.config.model


class BaseLLMProvider:
    """Provide shared chat, normalization, and overflow-recovery behavior."""

    # An empty name deliberately prevents provider-native tool compatibility.
    provider_name: str = ""

    # The model id the provider sends.
    model: Any = _ConfiguredModel()

    # The ``provider/name[@variations]`` it was built from; empty without one.
    _llm_identifier: str = ""

    # A fork uses its origin's SDK client; closing the fork leaves it open.
    _borrowed_client: bool = False

    # What the last answer used, and what requests without one used, until it is counted.
    _last_usage: dict[str, Any] = {}
    lost_usage: tuple[dict[str, Any], ...] = ()
    # The context size that a refusal for length named, or that the server of the
    # model tells; 0 until one did.
    told_window: int = 0

    # Whether the model takes no tools and writes its calls as text.
    calls_in_text: bool = False

    # Configured whole-request byte target for inline images; ``None`` disables it.
    _request_max_bytes: int | None = None
    _last_request_measure: RequestMeasure | None = None

    # What the model takes beside text, as names in ``types.TAKES``: ``takes`` from its
    # preset, ``told_takes`` from the server that runs it; None where nothing says it.
    takes: tuple[str, ...] | None = None
    told_takes: tuple[str, ...] | None = None
    # The kinds of recordings that requests of this provider have a place for.
    plays: frozenset[str] = frozenset()

    # Supported native tools auto-register unless the creature explicitly disables them.
    provider_native_tools: frozenset[str] = frozenset()

    # The ``ProviderKeys`` it takes its key from; None for a key that was given to it.
    # Forks and siblings share them.
    keys: Any = None
    _api_key: str | None = None
    # The key of the request under way, also when the user chose another meanwhile.
    _asked_key: str | None = None

    def __init__(self, config: LLMConfig | None = None):
        refuse_real_provider(self)
        self.config = config or LLMConfig(model="")
        self._last_tool_calls: list[NativeToolCall] = []
        self._emergency_drop_callbacks: list[Callable[[list[dict[str, Any]]], None]] = (
            []
        )
        self._context_repair_callbacks: list[Callable[[ContextRepair], None]] = []
        self._key_callbacks: list[Callable[[dict[str, Any]], None]] = []
        # The ids of the keys that refused the request under way.
        self._tried_keys: set[str] = set()
        # Host compaction gets one chance to shrink context before destructive recovery.
        self._overflow_rescue: Callable[[], Any] | None = None
        self._request_ceiling = RequestCeiling()

    def cache_lifetime(self) -> float:
        """Seconds after a request in which its prompt may still be in a cache."""
        return UNSTATED

    def cache_promise(self) -> float | None:
        """Seconds after a request in which its prompt is in a cache; None: unknown."""
        return None

    def keep_cache_route(self, origin: Any) -> None:
        """Send the requests of this fork to where those of ``origin`` are cached."""

    def takes_added_tools(self) -> bool:
        """Whether a user message may bring tools, as ``ADDED_TOOLS_KEY`` holds them.

        Without it a new tool changes the tool list, which begins the cached prompt.
        """
        return self._can_add_tools() and not has_refused(self._endpoint())

    def _can_add_tools(self) -> bool:
        """Whether the API and model are documented to take added tools."""
        return False

    @property
    def refused_kinds(self) -> frozenset[str]:
        """The kinds of recordings that the service refused for this model."""
        return refused_by(self._endpoint())

    def is_at(self, endpoint: tuple[str, str, str]) -> bool:
        """Whether its requests go to the model that ``endpoint`` names."""
        return self._endpoint() == endpoint

    def _endpoint(self) -> tuple[str, str, str]:
        base = str(getattr(self, "base_url", "") or "")
        return type(self).__name__, base, self.config.model

    def _place_added_tools(
        self, messages: list[dict[str, Any]], tools: list[ToolSchema] | None
    ) -> tuple[list[dict[str, Any]], list[ToolSchema] | None]:
        """The request with added tools in the list, for a provider that takes no others."""
        added = [tool for message in messages for tool in added_schemas(message)]
        if not added or self.takes_added_tools():
            return messages, tools
        plain = [
            {key: value for key, value in message.items() if key != ADDED_TOOLS_KEY}
            for message in messages
        ]
        return plain, [*(tools or ()), *added]

    async def learn_room(self) -> Served | None:
        """Ask the server of the model how much context it gives; None for others."""
        return None

    async def _ask_room(self, base_url: str, key: str) -> Served | None:
        """The answer of a server on this network, whose context holds from now on."""
        if not is_near(base_url):
            return None
        served = await ask_server(base_url, self.config.model, key, load=True)
        if served is not None:
            self.told_window, self.told_takes = served.room, served.takes
        return served

    async def close(self) -> None:
        """No-op cleanup for providers without persistent resources."""

    def check_credentials(self) -> None:
        """Raise when credentials looked up only at request time are missing."""

    def fork(self) -> "BaseLLMProvider":
        """Return a sibling for an independent conversation.

        The fork shares model, credentials and HTTP client, and owns its
        transport session, per-turn result state and host hooks (none until
        its host registers them), so concurrent conversations never see each
        other's tool calls, continuation state or recovery callbacks.
        """
        clone = copy.copy(self)
        for name, factory in _FORK_FRESH_STATE.items():
            setattr(clone, name, factory())
        clone._overflow_rescue = None
        clone._borrowed_client = True
        for name in ("extra_body", "_extra_headers"):
            value = getattr(self, name, None)
            if isinstance(value, dict):
                setattr(clone, name, dict(value))
        clone._reset_fork_state()
        return clone

    def _reset_fork_state(self) -> None:
        """Drop transport state a fork must not share; providers with sessions override."""

    async def _try_overflow_rescue(
        self, current: list[dict[str, Any]] | None = None
    ) -> list[dict[str, Any]] | None:
        """Request compacted context, rejecting rescues that do not shrink it."""
        rescue = getattr(self, "_overflow_rescue", None)
        if rescue is None:
            return None
        try:
            rescued = await rescue()
        except Exception as e:
            logger.warning("overflow rescue hook failed", error=str(e), exc_info=True)
            return None
        if not rescued:
            return None
        # With a small context the system prompt or what was given became shorter instead.
        shorter = room_of(self).small and rescued != current
        if current is not None and len(rescued) >= len(current) and not shorter:
            logger.warning(
                "overflow rescue did not shrink the conversation; ignoring",
                rescued_messages=len(rescued),
                current_messages=len(current),
            )
            return None
        logger.warning("provider_overflow_rescued", messages=len(rescued))
        return list(rescued)

    async def _recover_from_overflow(
        self,
        current: list[dict[str, Any]],
        state: "OverflowRecoveryState",
    ) -> list[dict[str, Any]] | None:
        """Try host compaction, then one emergency tool-round drop."""
        if not state.rescue_attempted:
            state.rescue_attempted = True
            rescued = await self._try_overflow_rescue(current)
            if rescued is not None:
                return rescued
        if not state.drop_attempted:
            state.drop_attempted = True
            dropped, recovered = drop_last_tool_round(current)
            if dropped:
                self._notify_emergency_drop(recovered)
                logger.warning(
                    "provider_emergency_drop",
                    dropped=dropped,
                    recovered_messages=len(recovered),
                )
                return recovered
        return None

    async def _recover_context(
        self,
        cls: ErrorClass,
        exc: BaseException,
        current: list[dict[str, Any]],
        state: OverflowRecoveryState,
    ) -> list[dict[str, Any]] | None:
        """Return a reduced request for an overflow, oversize or content rejection.

        A refusal of the key gives the same request once another key was taken.
        ``None`` means no stage is left and the error should be raised. The note
        written into the reduced request reports the provider's own refusal text,
        including a non-JSON response body.
        """
        hide_secret(exc, self._asked_key or self._api_key or "")
        if (
            any(message.get(ADDED_TOOLS_KEY) for message in current)
            and self.takes_added_tools()
            and may_refuse_added_tools(exc, cls)
        ):
            logger.warning(
                "provider_added_tools_refused",
                model=self.config.model,
                error=own_words(exc)[:300],
            )
            remember_refusal(self._endpoint())
            raise AddedToolsRefused from exc
        if cls in (ErrorClass.CONTENT, ErrorClass.USER_ERROR, ErrorClass.SERVER):
            if refused := refusal_of(own_words(exc), current):
                logger.warning(
                    "provider_recording_refused", kinds=sorted(refused.kinds)
                )
                remember_refused(self._endpoint(), refused.kinds)
                raise refused from exc
        if cls is ErrorClass.OVERFLOW:
            self.told_window = told_room(complaint_of(exc))[0] or self.told_window
            return await self._recover_from_overflow(current, state)
        if cls is ErrorClass.OVERSIZE:
            return await self._recover_from_oversize(current, state, own_words(exc))
        if cls is ErrorClass.CONTENT:
            return self._recover_from_content_error(current, state, own_words(exc))
        if await self.take_next_key(exc) or await self._key_has_rested(exc, state):
            return list(current)
        return None

    def request_ceiling(self) -> RequestCeiling:
        """The learned byte ceiling this provider shares with its forks and siblings."""
        return self.__dict__.setdefault("_request_ceiling", RequestCeiling())

    def share_request_ceiling(self, other: "BaseLLMProvider") -> None:
        """Make ``other`` (a sibling on the same endpoint) use this provider's ceiling."""
        other._request_ceiling = self.request_ceiling()

    def _request_byte_target(self) -> int | None:
        """The byte target the next request's images are compressed toward."""
        return effective_target(
            self._request_max_bytes, self.request_ceiling().max_bytes
        )

    def _fit_request_sync(
        self, body: dict[str, Any], provider: str = ""
    ) -> dict[str, Any]:
        """Fit ``body`` to the byte target and record its size; blocking, CPU only."""
        fitted, measure = fit_request(
            body, self._request_byte_target(), provider=provider
        )
        self._last_request_measure = measure
        return fitted

    async def _fit_request(
        self, body: dict[str, Any], provider: str = ""
    ) -> dict[str, Any]:
        """Fit ``body`` to the byte target off the event loop and record its size."""
        return await asyncio.to_thread(self._fit_request_sync, body, provider)

    def _shrink_request_budget(self, state: OverflowRecoveryState) -> bool:
        """Lower the learned ceiling below the refused request when a refit can help.

        It helps only while the request carries images (or was never scanned)
        and each refit actually came out smaller than the last refused one.
        """
        measure = self._last_request_measure
        if (
            measure is None
            or measure.image_count == 0
            or state.shrinks >= MAX_REQUEST_SHRINKS
            or (
                state.refused_bytes is not None and measure.bytes >= state.refused_bytes
            )
        ):
            return False
        state.refused_bytes = measure.bytes
        ceiling = self.request_ceiling().lower(measure.bytes)
        if ceiling >= measure.bytes:
            return False
        state.shrinks += 1
        logger.warning(
            "provider_request_ceiling",
            refused_bytes=measure.bytes,
            ceiling_bytes=ceiling,
            attempt=state.shrinks,
        )
        return True

    async def _recover_from_oversize(
        self,
        current: list[dict[str, Any]],
        state: OverflowRecoveryState,
        reason: str,
    ) -> list[dict[str, Any]] | None:
        """Refit images under a lower ceiling, then repair content, then drop context."""
        if self._shrink_request_budget(state):
            return list(current)
        repaired = self._recover_from_content_error(current, state, reason)
        if repaired is not None:
            return repaired
        return await self._recover_from_overflow(current, state)

    def _recover_from_content_error(
        self,
        current: list[dict[str, Any]],
        state: OverflowRecoveryState,
        reason: str,
    ) -> list[dict[str, Any]] | None:
        """Walk the repair ladder: newest media, all media, newest tool round.

        Each stage runs at most once per request. The first stage that changes
        the request is reported to the host so its conversation drops the same
        content; the retry then carries the note instead of the refused part.
        """
        while state.content_stage < len(CONTENT_REPAIR_LADDER):
            kind, scope = CONTENT_REPAIR_LADDER[state.content_stage]
            state.content_stage += 1
            repair = ContextRepair(kind=kind, scope=scope, reason=reason)
            changed, repaired = repair.apply(current)
            if not changed:
                continue
            logger.warning(
                "provider_content_repair",
                kind=kind,
                scope=scope,
                changed=changed,
                error=reason[:300],
            )
            self._notify_context_repair(repair)
            return repaired
        return None

    def on_context_repair(self, callback: Callable[[ContextRepair], None]) -> None:
        """Register a callback that replays a content repair on the host conversation."""
        self.__dict__.setdefault("_context_repair_callbacks", []).append(callback)

    def _notify_context_repair(self, repair: ContextRepair) -> None:
        for callback in list(getattr(self, "_context_repair_callbacks", ())):
            try:
                callback(repair)
            except Exception as exc:  # pragma: no cover - callbacks are external
                logger.warning(
                    "Context-repair callback failed", error=str(exc), exc_info=True
                )

    @property
    def last_tool_calls(self) -> list[NativeToolCall]:
        """Tool calls from the last streaming response (native mode only)."""
        return self._last_tool_calls

    @property
    def last_usage(self) -> dict[str, int]:
        """Return provider-specific token usage from the last completion."""
        return self._last_usage

    def _begin_usage(self) -> None:
        """A request begins or was given up: what the one before it used is lost."""
        if self._last_usage:
            self.lost_usage = (*self.lost_usage, self._last_usage)
        self._last_usage = {}

    @property
    def answer_was_cut(self) -> bool:
        """Whether the last answer ends in the middle, at a limit for its length."""
        return getattr(self, "_answer_cut", False)

    @property
    def last_assistant_content_parts(self) -> list[Any] | None:
        """Return structured content from the last turn, or ``None`` for text-only."""
        return getattr(self, "_last_assistant_parts", None) or None

    @property
    def last_assistant_extra_fields(self) -> dict[str, Any]:
        """Return provider fields that must round-trip with the assistant message."""
        return getattr(self, "_last_assistant_extra_fields", {}) or {}

    def reload_credentials(self) -> bool:
        """Rebuild provider credentials when supported, reporting whether they changed."""
        return self._take_first_key() if self.keys is not None else False

    def _take_first_key(self) -> bool:
        """Use the key that comes first now (requires blocking); whether it is another."""
        key = self.keys.first()
        if key is None or key.secret == self._api_key:
            return False
        self._use_key(key.secret)
        return True

    def _use_key(self, secret: str) -> None:
        """Send the next requests with ``secret``."""
        self._api_key = secret

    async def _key_ready(self) -> None:
        """Before a request: take the key that comes first, where there are several."""
        if self.keys is not None and not self._tried_keys and self.keys.matters:
            key = await asyncio.to_thread(self.keys.first)
            if key is not None and key.secret != self._api_key:
                self._use_key(key.secret)
        self._asked_key = self._api_key

    async def take_next_key(self, exc: BaseException) -> bool:
        """Take the next key after a refusal that is about the key; whether there is one
        to ask at once."""
        secret, tried = self._asked_key or self._api_key, self._tried_keys
        if self.keys is None or not secret:
            return False
        key = await asyncio.to_thread(self.keys.refused, secret, exc, tried)
        if key is None:
            return False
        if key.secret != self._api_key:
            self._use_key(key.secret)
        self._asked_key = key.secret
        return True

    async def _key_has_rested(
        self, exc: BaseException, state: OverflowRecoveryState
    ) -> bool:
        """Once all keys were asked, wait for the one that rests the shortest time.

        Not for longer, and not more often, than a request waits for a single key.
        """
        policy = getattr(self, "_retry_policy", None)
        if not self._tried_keys or policy is None or not self.keys.matters:
            return False
        back = await asyncio.to_thread(self.keys.returns_at, exc)
        wait_s = back - time.time() if back is not None else LONGEST_RETRY_S + 1
        if state.key_waits >= policy.max_retries or wait_s > LONGEST_RETRY_S:
            return False
        state.key_waits += 1
        tell_again(state.key_waits, policy.max_retries)
        await asyncio.sleep(max(0.0, wait_s))
        self._tried_keys = set()
        await self._key_ready()
        return True

    def on_key_change(self, callback: Callable[[dict[str, Any]], None]) -> None:
        """Register a callback that hears which key is used in place of which."""
        self.__dict__.setdefault("_key_callbacks", []).append(callback)

    async def _key_works(self, since: float, *, done: bool = False) -> None:
        """The answer to the request of ``since`` begins, or is ``done``: tell once with
        which key, when it is not the usual one."""
        secret = self._asked_key or self._api_key
        if self.keys is None or not secret:
            return
        if done:
            await asyncio.to_thread(self.keys.answered, secret, since)
            return
        if not self._key_callbacks or not self.keys.matters:
            return
        if news := await asyncio.to_thread(self.keys.news, secret):
            for callback in list(self._key_callbacks):
                callback(news)

    def translate_provider_native_tool(self, tool: Any) -> dict | None:
        """Return a provider-native wire schema, or ``None`` if unsupported."""
        return None

    def on_emergency_drop(
        self, callback: Callable[[list[dict[str, Any]]], None]
    ) -> None:
        """Register a callback invoked with recovered messages after a drop."""
        self._emergency_drop_callbacks.append(callback)

    def _notify_emergency_drop(self, messages: list[dict[str, Any]]) -> None:
        """Notify callbacks that provider-side recovery changed context."""
        for callback in list(self._emergency_drop_callbacks):
            try:
                callback(messages)
            except Exception as exc:  # pragma: no cover - callbacks are external
                logger.warning(
                    "Emergency-drop callback failed", error=str(exc), exc_info=True
                )

    def with_model(self, name: str) -> "BaseLLMProvider":
        """Return a sibling provider configured for ``name``.

        Providers with external clients should override this to preserve
        connection pools. The base implementation only supports no-op reuse.
        """
        if not name or name == self.config.model:
            return self
        raise ValueError(f"Provider {type(self).__name__} cannot switch to {name}")

    def _normalize_messages(
        self,
        messages: list[Message] | list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Convert messages to API format."""
        if not messages:
            return []

        if isinstance(messages[0], dict):
            return messages  # type: ignore

        return [msg.to_dict() for msg in messages]  # type: ignore

    def stop_retrying(self) -> None:
        """Let the first failure of a request reach the caller at once."""
        self._retry_policy = RetryPolicy(max_retries=0)

    async def chat(
        self,
        messages: list[Message] | list[dict[str, Any]],
        *,
        stream: bool = True,
        tools: list[ToolSchema] | None = None,
        provider_native_tools: list[Any] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        """Normalize messages and delegate streaming or completion to the provider."""
        self._last_tool_calls = []
        self._last_usage = {}
        self._tried_keys = set()
        answered, came, since = False, False, time.time()
        try:
            asked = self._chat_chunks(
                self._normalize_messages(messages),
                stream,
                tools,
                provider_native_tools,
                kwargs,
            )
            async with closed_after(asked):
                async for chunk in asked:
                    if not came:
                        came = True
                        await self._key_works(since)
                    yield chunk
            answered = True
            if not came:
                await self._key_works(since)
            await self._key_works(since, done=True)
        finally:
            if not answered:
                self._begin_usage()

    async def _chat_chunks(
        self,
        normalized: list[dict[str, Any]],
        stream: bool,
        tools: list[ToolSchema] | None,
        provider_native_tools: list[Any] | None,
        kwargs: dict[str, Any],
    ) -> AsyncIterator[str]:
        """Yield the answer, asked again where the endpoint refuses added tools."""
        if not stream:
            yield (await self._complete(normalized, kwargs)).content
            return
        came = False
        while True:
            sent, offered = self._place_added_tools(normalized, tools)
            provider_stream = self._stream_chat(
                sent,
                tools=offered,
                provider_native_tools=provider_native_tools,
                **kwargs,
            )
            try:
                async for chunk in provider_stream:
                    came = True
                    yield chunk
                return
            except AddedToolsRefused:
                continue
            except Exception as exc:
                hide_secret(exc, self._asked_key or self._api_key or "")
                if came or has_begun_calls():
                    raise
                if not await self.take_next_key(exc):
                    raise
            finally:
                close = getattr(provider_stream, "aclose", None)
                if close is not None:
                    await close()

    async def chat_complete(
        self,
        messages: list[Message] | list[dict[str, Any]],
        **kwargs: Any,
    ) -> ChatResponse:
        """Default complete implementation."""
        self._last_usage = {}
        self._tried_keys = set()
        answered, since = False, time.time()
        try:
            answer = await self._complete(self._normalize_messages(messages), kwargs)
            answered = True
        finally:
            if not answered:
                self._begin_usage()
        await self._key_works(since)
        await self._key_works(since, done=True)
        return answer

    async def _complete(
        self, messages: list[dict[str, Any]], kwargs: dict[str, Any]
    ) -> ChatResponse:
        while True:
            sent, offered = self._place_added_tools(messages, kwargs.get("tools"))
            # A request that offers no tools stays one without them.
            tools = {"tools": offered} if "tools" in kwargs else {}
            try:
                return await self._complete_chat(sent, **{**kwargs, **tools})
            except AddedToolsRefused:
                continue
            except Exception as exc:
                hide_secret(exc, self._asked_key or self._api_key or "")
                if not await self.take_next_key(exc):
                    raise

    async def _stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[ToolSchema] | None = None,
        provider_native_tools: list[Any] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        """Stream provider output; subclasses must implement this method."""
        raise NotImplementedError("Subclass must implement _stream_chat")
        yield  # Preserve the async-generator contract for type checkers.

    async def _complete_chat(
        self,
        messages: list[dict[str, Any]],
        **kwargs: Any,
    ) -> ChatResponse:
        """Return a complete provider response; subclasses must implement this method."""
        raise NotImplementedError("Subclass must implement _complete_chat")
