"""The SDK client of a provider, made at its first use instead of with the provider."""

import asyncio
import copy
import importlib
import threading
from collections.abc import Awaitable, Callable
from typing import Any

_imported: set[str] = set()


def import_sdk(name: str) -> None:
    """Import the SDK ``name`` (requires blocking)."""
    importlib.import_module(name)
    _imported.add(name)


def sdk_imported(name: str) -> bool:
    """Whether ``import_sdk`` finished for ``name`` in this process."""
    return name in _imported


class ClientSlot:
    """One SDK client that may not exist yet; sibling providers share the slot.

    ``get`` imports the SDK and builds the client, which can take seconds the
    first time in a process.
    """

    def __init__(
        self, build: Callable[[], Any] | None = None, client: Any = None
    ) -> None:
        self._build = build
        self._client = client
        self._closed = False
        self._lock = threading.Lock()

    @property
    def made(self) -> bool:
        """Whether ``get`` answers without building."""
        return self._client is not None or self._build is None

    def get(self) -> Any:
        """The client, built when nobody asked before (requires blocking)."""
        if not self.made:
            with self._lock:
                if self._client is None:
                    self._client = self._build()
        return self._client

    def is_closed(self) -> bool:
        """Whether the client was shut, or its place was before it was made."""
        if self._client is None:
            return self._closed
        is_closed = getattr(self._client, "is_closed", None)
        return bool(callable(is_closed) and is_closed())

    async def close(self) -> None:
        """Shut the client; one that was never made stays unmade."""
        self._closed = True
        if self._client is not None:
            await self._client.close()


class SdkClientMixin:
    """A provider whose client comes from an SDK that takes long to import."""

    _client_slot: ClientSlot
    _borrowed_client: bool
    _api_key: str | None
    keys: Any
    _key_ready: Callable[[], Awaitable[None]]

    def _new_client(self) -> Any:
        """Build an SDK client for the current key and endpoint."""
        raise NotImplementedError

    @property
    def _client(self) -> Any:
        return self._client_slot.get()

    @_client.setter
    def _client(self, client: Any) -> None:
        self._client_slot = ClientSlot(client=client)

    def _open_client(self) -> Any:
        """The SDK client, rebuilt if a previous ``close`` shut it."""
        if self._client_slot.is_closed():
            self._client_slot = ClientSlot(self._new_client)
            self._borrowed_client = False
        return self._client_slot.get()

    @property
    def client_prepared(self) -> bool:
        """Whether nothing is left for ``prepare_client`` to do ahead of a request."""
        return self._client_slot.made or self._client_slot.is_closed()

    def prepare_client(self) -> None:
        """Import and build what the next request needs (requires blocking)."""
        self._open_client()

    async def _client_ready(self) -> None:
        """Have the client made without holding up the event loop, for the key in turn."""
        await self._key_ready()
        slot = self._client_slot
        if slot.is_closed() or not slot.made:
            await asyncio.to_thread(self.prepare_client)

    def _use_key(self, secret: str) -> None:
        """Send the next requests with ``secret``.

        Each key has one client, which all providers that share the keys use; requests
        under way go on with that of the key before.
        """
        slots = self.keys.clients
        slots.setdefault(self._api_key, self._client_slot)
        self._api_key = secret
        slot = slots.get(secret)
        if slot is None or slot.is_closed():
            maker = copy.copy(self)
            slot = slots[secret] = ClientSlot(maker._new_client)
        self._client_slot = slot

    async def _close_clients(self) -> None:
        """Shut the clients of all keys, unless they belong to another provider."""
        if self._borrowed_client:
            return
        others = self.keys.clients.values() if self.keys is not None else ()
        for slot in dict.fromkeys((self._client_slot, *others)):
            await slot.close()

    def _replace_client(self) -> ClientSlot | None:
        """Take a new client for changed credentials; answers the own old one."""
        old = None if self._borrowed_client else self._client_slot
        self._client_slot = ClientSlot(self._new_client)
        self._borrowed_client = False
        return old


def prepare_in_background(provider: Any) -> None:
    """Have the client of ``provider`` made by a thread of its own, if it has one to make."""
    if getattr(provider, "client_prepared", True):
        return
    threading.Thread(
        target=_prepare, args=(provider,), name="llm-client", daemon=True
    ).start()


def _prepare(provider: Any) -> None:
    try:
        provider.prepare_client()
    except Exception:
        # The request that needs the client meets the same error and tells it.
        return


__all__ = [
    "ClientSlot",
    "SdkClientMixin",
    "import_sdk",
    "prepare_in_background",
    "sdk_imported",
]
