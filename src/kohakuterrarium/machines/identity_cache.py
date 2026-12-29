"""Worker-side identity cache for the hybrid identity model.

Workers resolve identity data locally first, then fetch it from the
controller and cache it with type-specific TTLs. Concurrent requests for
the same record share one underlying fetch.
"""

import asyncio
import time
import weakref
from contextlib import suppress
from typing import Any

from kohakuterrarium.laboratory._internal.client import RequestRefusedError
from kohakuterrarium.laboratory.protocols import LabSender
from kohakuterrarium.llm.profiles.api_keys import (
    PROVIDER_KEY_MAP,
    ApiKey,
    KeyList,
    local_key_list,
)
from kohakuterrarium.llm.presets.store import load_presets
from kohakuterrarium.llm.profiles.backends import load_backends
from kohakuterrarium.llm.codex.auth import CodexTokens, _default_token_path
from kohakuterrarium.llm.profiles.resolve import _builtin_preset_definitions
from kohakuterrarium.machines.profile_record import profile_record
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

_first_usable = deferred("kohakuterrarium.llm.keys.choosing:first_usable")
_known = deferred("kohakuterrarium.llm.keys.states:KeyState.of_dict")

logger = get_logger(__name__)


HOST_NODE = "_host"
NAMESPACE = "studio.identity"

# Short key TTLs propagate revocation quickly; profiles and MCP configs change
# less frequently and can remain cached longer.
DEFAULT_KEY_TTL_SECONDS = 30.0
DEFAULT_PROFILE_TTL_SECONDS = 300.0
DEFAULT_MCP_TTL_SECONDS = 300.0
# How long a model of this machine waits for the price its host knows.
PRICE_WAIT_SECONDS = 2.0


class IdentityNotFound(KeyError):
    """Raised when the controller has no matching identity record."""


class _Entry:
    __slots__ = ("value", "expires_at")

    def __init__(self, value: Any, expires_at: float) -> None:
        self.value = value
        self.expires_at = expires_at


class IdentityCache:
    """Resolve and cache worker identity data from local files or host RPCs.

    Async getters coalesce cache misses by key. Synchronous consumers must
    prefetch and then use the non-blocking lookup methods.
    """

    def __init__(
        self,
        sender: LabSender,
        *,
        host_node: str = HOST_NODE,
        request_timeout: float = 5.0,
        key_ttl: float = DEFAULT_KEY_TTL_SECONDS,
        profile_ttl: float = DEFAULT_PROFILE_TTL_SECONDS,
        mcp_ttl: float = DEFAULT_MCP_TTL_SECONDS,
    ) -> None:
        self._sender = sender
        self._host = host_node
        self._timeout = request_timeout
        self._key_ttl = key_ttl
        self._profile_ttl = profile_ttl
        self._mcp_ttl = mcp_ttl
        self._keys: dict[str, _Entry] = {}
        # All keys of the providers of which the host lent several.
        self._key_lists: dict[str, KeyList] = {}
        self._profiles: dict[str, _Entry] = {}
        self._mcp: dict[str, _Entry] = {}
        # A host has one ChatGPT subscription, so Codex tokens use a fixed key.
        self._codex: dict[str, _Entry] = {}
        # Where a login that has run out is asked for again, and which are now.
        self._loop: asyncio.AbstractEventLoop | None = None
        self._renewing: dict[str, asyncio.Task] = {}
        # Why the host does not tell how sessions are summarized, and until when.
        self._summary_refused: RequestRefusedError | None = None
        self._ask_summary_at = 0.0
        # Weak references discard per-key locks after all concurrent waiters
        # release them, preventing growth from one-time cache keys.
        self._locks: "weakref.WeakValueDictionary[str, asyncio.Lock]" = (
            weakref.WeakValueDictionary()
        )

    async def get_api_key(self, provider: str) -> str:
        return await self._fetch(
            "key", provider, self._keys, self._key_ttl, self._fetch_api_key
        )

    async def get_profile(self, name: str) -> dict[str, Any]:
        return await self._fetch(
            "profile",
            name,
            self._profiles,
            self._profile_ttl,
            self._fetch_profile,
        )

    async def get_mcp_server(self, name: str) -> dict[str, Any]:
        return await self._fetch("mcp", name, self._mcp, self._mcp_ttl, self._fetch_mcp)

    async def get_compact_model(self) -> str:
        """The host's model for compactions now, ``""`` for the creature's own."""
        body = await self._request("get_compact_model", {})
        return str(body.get("model") or "")

    async def get_compact_when_idle(self) -> int:
        """From how many tokens on the host has idle conversations compacted.

        0 for never, which a host that does not know the setting also means.
        """
        body = await self._request("get_compact_model", {})
        return int(body.get("when_idle") or 0)

    async def get_session_summary(self) -> dict[str, Any]:
        """How the host has sessions summarized now.

        A host that does not tell it is asked again only after a while.
        """
        if (
            self._summary_refused is not None
            and time.monotonic() < self._ask_summary_at
        ):
            raise self._summary_refused
        try:
            return await self._request("get_session_summary", {})
        except RequestRefusedError as exc:
            self._summary_refused = exc
            self._ask_summary_at = time.monotonic() + self._profile_ttl
            raise

    async def get_pictures(self, selector: str, own_provider: str) -> dict[str, Any]:
        """The host's choice for pictures now, or ``selector`` with what it needs."""
        body = {"selector": selector, "own_provider": own_provider}
        return await self._request("get_pictures", body)

    async def get_default_model(self) -> str:
        """The host's default model now, ``""`` without one."""
        body = await self._request("get_default_model", {})
        return str(body.get("model") or "")

    async def get_codex_token(self) -> dict[str, Any]:
        """Return Codex OAuth tokens cached with the API-key TTL."""
        return await self._fetch(
            "codex", "_singleton", self._codex, self._key_ttl, self._fetch_codex
        )

    def sync_codex_tokens(self):
        """Return worker-local or cached Codex tokens without blocking.

        Worker-local tokens take precedence because OAuth refresh state is
        process-scoped and a host token can cause refresh mismatches.
        """
        # Reading the file directly avoids re-entering this registered resolver.
        local = _read_local_codex_tokens()
        if local is not None:
            return local
        data = self._lent("codex", "_singleton", self._codex)
        if not isinstance(data, dict) or not data.get("access_token"):
            return None
        return CodexTokens(
            access_token=data["access_token"],
            refresh_token=data.get("refresh_token", ""),
            expires_at=data.get("expires_at", 0),
            id_token=data.get("id_token", ""),
            account_id=data.get("account_id", ""),
        )

    async def renew_codex_tokens(self) -> CodexTokens | None:
        """Ask the host again for the Codex login it lent; None when it has none."""
        self.invalidate(kind="codex")
        try:
            await self.get_codex_token()
        except Exception as exc:
            logger.warning("the host lends no Codex login", error=str(exc))
            return None
        return self.sync_codex_tokens()

    async def prefetch_for_codex_if_needed(self) -> None:
        """Warm the Codex token cache, ignoring missing credentials."""
        try:
            await self.get_codex_token()
        except IdentityNotFound:
            pass
        except Exception:  # pragma: no cover - defensive
            logger.warning("prefetch_for_codex_if_needed failed", exc_info=True)

    def sync_api_key(self, provider: str) -> str:
        """Return a worker-local or cached API key without blocking.

        Local credentials take precedence. An empty string indicates a miss. A key
        past its time is used once more while the host is asked for it again.
        """
        # The private loader honors KT_CONFIG_DIR without re-entering this
        # registered resolver through the public accessor.
        local = _read_local_api_key(provider)
        if local:
            return local
        key = self._lent("key", provider, self._keys)
        return key if isinstance(key, str) else ""

    def sync_key_list(self, provider: str) -> KeyList | None:
        """All keys of ``provider`` without blocking; None unless it has several."""
        own = _local_keys(provider)
        if not own.keys and self._lent("key", provider, self._keys):
            own = self._key_lists.get(provider, own)
        return own if len(own.keys) > 1 else None

    def tell_host(self, provider: str, key: ApiKey, state: Any) -> None:
        """Let the host know what became of a key it lent; callable from any thread."""
        lent = self._key_lists.get(provider)
        if self._loop is None or lent is None or key.id not in _ids(lent):
            return
        told = {"state": state.to_dict() if state is not None else None}
        note = self._note_key({"provider": provider, "id": key.id, **told})
        try:
            asyncio.run_coroutine_threadsafe(note, self._loop)
        except RuntimeError:  # The loop closed during shutdown.
            note.close()

    async def _note_key(self, body: dict[str, Any]) -> None:
        try:
            await self._request("note_key", body)
        except Exception as exc:
            # A host of an older version keeps its own account of the keys.
            logger.debug("the host was not told of a key", error=str(exc))

    def _lent(self, kind: str, name: str, cache: dict[str, _Entry]) -> Any:
        """The login the host lent, renewed in the background when it has run out."""
        entry = cache.get(name)
        if entry is None:
            return None
        if entry.expires_at <= time.monotonic() and self._loop is not None:
            with suppress(RuntimeError):  # The loop closed during shutdown.
                self._loop.call_soon_threadsafe(self._renew_soon, kind, name, cache)
        return entry.value

    def _renew_soon(self, kind: str, name: str, cache: dict[str, _Entry]) -> None:
        at = f"{kind}:{name}"
        if at not in self._renewing:
            task = asyncio.ensure_future(self._renew(kind, name, cache))
            self._renewing[at] = task
            task.add_done_callback(lambda _task: self._renewing.pop(at, None))

    async def _renew(self, kind: str, name: str, cache: dict[str, _Entry]) -> None:
        """Ask again for a login; one the host no longer lends is forgotten."""
        try:
            await (self.get_api_key(name) if kind == "key" else self.get_codex_token())
        except (IdentityNotFound, RequestRefusedError) as exc:
            cache.pop(name, None)
            if kind == "key":
                self._key_lists.pop(name, None)
            logger.warning("the host lends a login no more", login=name, error=str(exc))
        except Exception as exc:
            logger.debug("login not renewed", login=name, error=str(exc))

    async def prefetch_for_provider(self, provider: str) -> None:
        """Warm one provider's cache, ignoring missing credentials."""
        try:
            await self.get_api_key(provider)
        except IdentityNotFound:
            # A creature may obtain credentials elsewhere or not require them.
            pass
        except Exception:  # pragma: no cover - defensive
            logger.warning(
                "prefetch_for_provider failed",
                extra={"provider": provider},
                exc_info=True,
            )

    def invalidate(self, *, kind: str, name: str | None = None) -> None:
        """Drop cache entries.

        ``kind`` is ``"key" | "profile" | "mcp" | "all"``.  ``name``
        when set restricts the drop to one entry; otherwise the whole
        kind is cleared.
        """
        if kind == "all":
            self._keys.clear()
            self._profiles.clear()
            self._mcp.clear()
            self._codex.clear()
            return
        target = {
            "key": self._keys,
            "profile": self._profiles,
            "mcp": self._mcp,
            "codex": self._codex,
        }.get(kind)
        if target is None:
            raise ValueError(f"unknown kind {kind!r}")
        if name is None:
            target.clear()
        else:
            target.pop(name, None)

    async def _fetch(
        self,
        kind: str,
        key: str,
        cache: dict[str, _Entry],
        ttl: float,
        fetcher,
    ) -> Any:
        now = time.monotonic()
        entry = cache.get(key)
        if entry is not None and entry.expires_at > now:
            return entry.value
        lock_key = f"{kind}:{key}"
        # The local strong reference keeps this weakly stored lock alive while
        # all concurrent waiters share it.
        lock = self._locks.get(lock_key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[lock_key] = lock
        async with lock:
            # Another task may have populated the entry while this task waited.
            now = time.monotonic()
            entry = cache.get(key)
            if entry is not None and entry.expires_at > now:
                return entry.value
            self._loop = asyncio.get_running_loop()
            value = await fetcher(key)
            cache[key] = _Entry(value, time.monotonic() + ttl)
            return value

    async def _fetch_api_key(self, provider: str) -> str:
        # Worker-local credentials intentionally override host credentials.
        local = _read_local_api_key(provider)
        if local:
            return local
        body = await self._request("get_api_key", {"provider": provider})
        self._key_lists.pop(provider, None)
        if rows := body.get("keys"):
            keys = tuple(
                ApiKey(row["key"], row["id"], row["name"], _known(row.get("state")))
                for row in rows
            )
            rotate = body.get("rotate") is not False
            self._key_lists[provider] = KeyList(provider, keys, rotate)
        return body["key"]

    async def _fetch_profile(self, name: str) -> dict[str, Any]:
        # Worker-local profiles intentionally override host profiles.
        local = profile_record(name, definitions=load_presets(include_remote=False))
        if local is not None:
            return await self._with_price_of_host(local)
        provider, sep, bare = name.partition("/")
        query = {"name": bare, "provider": provider} if sep else {"name": name}
        try:
            body = await self._request("get_profile", query)
        except IdentityNotFound:
            # Older hosts only serve user presets. Retain the worker's built-ins.
            fallback = profile_record(name, definitions=_builtin_preset_definitions())
            if fallback is None:
                raise
            return fallback
        profile = body["profile"]
        if sep and profile.get("provider") != provider:
            raise IdentityNotFound(name)
        return profile

    async def _with_price_of_host(self, local: dict[str, Any]) -> dict[str, Any]:
        """A model of this machine, with the price the host's user gave the same one."""
        if local.get("price") is not None:
            return local
        query = {"name": local["name"], "provider": local["provider"]}
        try:
            asked = self._request("get_profile", query)
            told = (await asyncio.wait_for(asked, PRICE_WAIT_SECONDS))["profile"]
        except Exception as exc:
            logger.debug("no price from the host", model=local["name"], error=str(exc))
            return local
        same = all(told.get(key) == local.get(key) for key in ("provider", "model"))
        price = told.get("price") if same else None
        return {**local, "price": price} if price is not None else local

    async def _fetch_mcp(self, name: str) -> dict[str, Any]:
        body = await self._request("get_mcp_server", {"name": name})
        return body["server"]

    async def _fetch_codex(self, _key: str) -> dict[str, Any]:
        # Process-bound worker tokens cannot safely be replaced by host tokens.
        local = _read_local_codex_tokens()
        if local is not None:
            return {
                "access_token": local.access_token,
                "refresh_token": local.refresh_token,
                "expires_at": local.expires_at,
                "id_token": local.id_token,
                "account_id": local.account_id,
            }
        body = await self._request("get_codex_token", {})
        tokens = dict(body["tokens"])
        # The clock of the host may differ from the one of this machine.
        if (left := tokens.pop("expires_in", None)) is not None:
            tokens["expires_at"] = time.time() + left
        return tokens

    async def _request(self, type_: str, body: dict[str, Any]) -> dict[str, Any]:
        resp = await self._sender.request(
            to_node=self._host,
            namespace=NAMESPACE,
            type=type_,
            body=body,
            timeout=self._timeout,
        )
        if isinstance(resp, dict) and "error" in resp:
            err = resp["error"]
            kind = err.get("kind", "unknown")
            msg = err.get("message", "")
            if kind == "not_found":
                raise IdentityNotFound(msg)
            if kind == "invalid":
                raise ValueError(msg)
            raise RuntimeError(f"{kind}: {msg}")
        return resp


def _read_local_api_key(provider: str) -> str:
    """Read a worker-local API key without invoking the resolver."""
    own = _local_keys(provider)
    if len(own.keys) > 1:
        return _first_usable(own).secret
    return own.keys[0].secret if own.keys else ""


def _local_keys(provider: str) -> KeyList:
    """The keys that this machine has itself."""
    backend = load_backends().get(provider)
    env = backend.api_key_env if backend else PROVIDER_KEY_MAP.get(provider, "")
    return local_key_list(provider, env)


def _ids(found: KeyList) -> set[str]:
    return {key.id for key in found.keys}


def _read_local_codex_tokens():
    """Read worker-local Codex tokens without invoking the resolver."""
    tokens = CodexTokens.load(path=_default_token_path())
    if tokens is not None and tokens.access_token:
        return tokens
    return None


__all__ = [
    "DEFAULT_KEY_TTL_SECONDS",
    "DEFAULT_MCP_TTL_SECONDS",
    "DEFAULT_PROFILE_TTL_SECONDS",
    "IdentityCache",
    "IdentityNotFound",
]
