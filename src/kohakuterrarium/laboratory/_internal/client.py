"""Client connector — connects out to a Laboratory host, runs envelope loops.

Manage a client's handshake, framed I/O, heartbeats, APP requests, and
reconnection. A refusal of the first handshake stops the connector; after that
every failure is followed by another attempt, with exponential backoff. One that the user
disconnected at the host stays off, and asks now and then whether it may come back.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Any

from kohakuterrarium.laboratory.config import (
    DEFAULT_REQUEST_TIMEOUT_SECONDS,
    ClientConfig,
)
from kohakuterrarium.laboratory._internal.app.app import (
    AppMessageError,
    ExtensionHandler,
    answer_not_available,
    build_app_envelope,
    build_reply,
    error_kind,
    handler_failed,
    new_request_id,
    parse_app_envelope,
)
from kohakuterrarium.laboratory._internal.backpressure import (
    BoundedSendBuffer,
)
from kohakuterrarium.laboratory._internal.envelope import (
    Envelope,
    EnvelopeDecodeError,
    EnvelopeKind,
)
from kohakuterrarium.laboratory._internal.protocol import (
    HOST_NODE_ID,
    LAB_PROTOCOL_VERSION,
    HelloPayload,
    OtherHostError,
    ProtocolError,
    RejectPayload,
    build_hello,
    pack_heartbeat,
    parse_reject,
    parse_welcome,
    too_old,
)
from kohakuterrarium.laboratory._internal.transport.base import (
    Connection,
    ConnectionClosed,
    ConnectionRefused,
    Transport,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.together import until_next

if TYPE_CHECKING:
    from kohakuterrarium.laboratory.pairing.joined import Joined, JoinedFile

line_of = deferred("kohakuterrarium.laboratory.pairing.address:line_of")
new_nonce = deferred("kohakuterrarium.laboratory._internal.proof:new_nonce")
answer_proof = deferred("kohakuterrarium.laboratory._internal.proof:answer_proof")

_log = get_logger(__name__)

# How often a removed machine looks whether it was paired anew.
_LOOK_SECONDS = 5.0


class ClientError(Exception):
    """Base class for ClientConnector errors."""


class AuthFailedError(ClientError):
    """Raised when the host rejects the Hello with ``reason='auth_failed'``."""


class ProtocolMismatchError(ClientError):
    """Raised when the host rejects with ``reason='protocol_mismatch'``."""


class InvalidNameError(ClientError):
    """Raised when the host rejects with ``reason='invalid_name'``."""


class NameConflictError(ClientError):
    """Raised when the host rejects with ``reason='name_conflict'``."""


class BlockedError(ClientError):
    """Raised when the host rejects with ``reason='blocked'``."""


class HostNotReadyError(ClientError):
    """Raised when the host rejects with ``reason='not_yet'``: it is not set up."""


class PartedError(ClientError):
    """Raised with the name of the host when its user disconnected this worker."""


class RemovedError(ClientError):
    """Raised with the name of the host when its user removed this paired machine."""


class RequestTimeoutError(TimeoutError):
    """Raised by :meth:`ClientConnector.request` when no response arrives.

    ``node`` is the asked one, empty where that is not known.
    """

    def __init__(self, message: str = "", *, node: str = "") -> None:
        super().__init__(message)
        self.node = node


class NodeStartingError(RequestTimeoutError):
    """The node process of this computer was still starting, so nothing was asked."""


class RequestEndedError(RequestTimeoutError):
    """A request known to get no result, so nobody waits for its timeout.

    A :class:`RequestTimeoutError`, because callers that handle a request nobody
    answers must handle this one too.
    """


class RequestAbortedError(RequestEndedError):
    """The connection to the other node ended, or there was none."""


class ServiceNotAvailableError(RequestEndedError):
    """The other node has no such service or operation now; the next request asks again."""


class OperationUnknownError(ServiceNotAvailableError):
    """The KohakuTerrarium of the other node is too old to know this request."""


class RequestFailedError(RequestEndedError):
    """The other node failed while it served the request; its log has the cause."""


class RequestRefusedError(RequestEndedError):
    """The host does not pass this request on to another node."""


class LinkLostError(ConnectionError):
    """The connection a message was meant for is gone."""


@dataclass(frozen=True)
class _OverLink:
    """An outbound envelope that is dropped once its connection is gone."""

    env: Envelope
    link: int


def checked_reply(reply: Any, *, to_node: str, namespace: str, type: str) -> Any:
    """Return ``reply``, or raise when it says that the request was not served."""
    match error_kind(reply):
        case "not_available":
            raise ServiceNotAvailableError(
                f"node {to_node!r} does not offer {namespace!r}"
            )
        case "unknown_type":
            raise OperationUnknownError(too_old(to_node))
        case "handler_failed":
            raise RequestFailedError(f"{namespace}/{type} failed on node {to_node!r}")
        case "not_connected":
            raise RequestAbortedError(
                f"node {to_node!r} is not connected ({namespace}/{type})", node=to_node
            )
        case "not_allowed":
            raise RequestRefusedError(
                f"this node may not ask node {to_node!r} for {namespace}/{type}"
            )
    return reply


def _parting(env: Envelope) -> RejectPayload | None:
    """What the host says with ``env`` when its user disconnects or removes this worker."""
    if env.kind is not EnvelopeKind.CONTROL or env.from_node != HOST_NODE_ID:
        return None
    try:
        said = parse_reject(env)
    except ProtocolError:
        return None
    return said if said.reason in ("disconnected", "removed") else None


async def _handshake_answer(conn: Connection) -> Envelope:
    """The next message of the host before the connection is made."""
    try:
        return Envelope.decode(await conn.recv_frame())
    except ConnectionClosed as exc:
        raise ConnectionClosed(f"welcome recv failed: {exc}") from exc
    except EnvelopeDecodeError as exc:
        raise ClientError(f"malformed handshake response: {exc}") from exc


InboundHandler = Callable[[Envelope], Awaitable[None]]


class LinkChange(Enum):
    """What happened to the connection of a worker."""

    CONNECTED = "connected"
    LOST = "lost"
    # No connection is made, for a reason that was not told yet; it is tried on.
    NOT_YET = "not_yet"
    # The user disconnected it at the host, whose name is the reason: it stays off, and
    # only asks now and then whether it may come back.
    PARTED = "parted"
    # The user removed it at the host, whose name is the reason: nothing is tried until
    # it is paired anew.
    REMOVED = "removed"


class ClientConnector:
    """Maintain an outbound connection to a Laboratory host."""

    def __init__(
        self,
        config: ClientConfig,
        transport: Transport,
        *,
        framework_version: str = "",
        on_change: Callable[[LinkChange, str], None] = lambda _change, _reason: None,
        wants_back: Callable[[], bool] = lambda: False,
        joined: "JoinedFile | None" = None,
    ) -> None:
        self._config = config
        # The pairing it comes with in place of a token, read anew for every attempt.
        self._joined = joined
        # The id of the one it tried last, and of the one the host does not know any more.
        self._tried = ""
        self._removed = ""
        # Whether the user here wants it to join again after it was disconnected there.
        self._wants_back = wants_back
        self._soon = asyncio.Event()
        # What the host said on this connection when its user parted from this worker.
        self._parted_by: RejectPayload | None = None
        # Told when a connection is made or lost, and why none is made.
        self._on_change = on_change
        self._transport = transport
        self._framework_version = framework_version
        self._client_id: str | None = None
        # Tells the host that a later connection comes from the same process.
        self._instance = new_request_id()
        self._connection: Connection | None = None
        # Number of the connection, counted over the life of this connector.
        self._link = 0
        self._send_buffer = BoundedSendBuffer(maxsize=config.backpressure_buffer_size)
        self._inbound_handlers: list[InboundHandler] = []
        self._stopped = False
        self._main_task: asyncio.Task | None = None
        self._read_task: asyncio.Task | None = None
        self._write_task: asyncio.Task | None = None
        self._heartbeat_task: asyncio.Task | None = None
        self._connected_event = asyncio.Event()
        self._disconnect_event = asyncio.Event()
        self._first_connect_done = asyncio.Event()
        self._first_connect_error: Exception | None = None
        self._app_extensions: dict[str, ExtensionHandler] = {}
        self._pending_requests: dict[str, asyncio.Future[Any]] = {}
        # Synchronous callbacks let stream consumers unblock when the host link
        # disappears; each receives the host node ID during teardown.
        self._disconnect_callbacks: list[Callable[[str], None]] = []

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def _own_name(self) -> str:
        """Whom its messages are from, also before the host has answered."""
        return self._client_id or self._config.client_name

    @property
    def client_id(self) -> str | None:
        """Assigned client id from the host's Welcome, or ``None``."""
        return self._client_id

    @property
    def is_connected(self) -> bool:
        return self._connected_event.is_set()

    @property
    def link(self) -> int:
        """Number of the present connection, 0 while there is none."""
        return self._link if self._connected_event.is_set() else 0

    async def linked(self) -> int:
        """Wait for a connection and return its number."""
        while not self.link:
            await self._connected_event.wait()
        return self.link

    def on_envelope(self, handler: InboundHandler) -> None:
        """Register a handler called for every inbound envelope."""
        self._inbound_handlers.append(handler)

    async def start(self) -> None:
        """Start the connector. Returns after the first successful handshake.

        A host that is away or not set up yet is waited for. When it refuses the
        handshake (auth, protocol mismatch, name),
        the matching :class:`ClientError` subclass is raised and the
        connector stops.
        """
        if self._main_task is not None:
            raise RuntimeError("ClientConnector already started")
        _log.info(
            "lab client starting",
            client_name=self._config.client_name,
            host_url=self._config.host_url,
        )
        self._main_task = asyncio.create_task(self._main_loop())
        await self._first_connect_done.wait()
        if self._first_connect_error is not None:
            err = self._first_connect_error
            _log.error(
                "lab client failed initial connect",
                client_name=self._config.client_name,
                host_url=self._config.host_url,
                error=str(err),
            )
            await self.stop()
            raise err

    def try_now(self) -> None:
        """Try to connect at once instead of at the next time."""
        self._soon.set()

    async def stop(self) -> None:
        if self._stopped:
            return
        self._stopped = True
        _log.info(
            "lab client stopping",
            client_name=self._config.client_name,
            client_id=self._client_id,
        )
        if self._main_task is not None:
            self._main_task.cancel()
        await self._tear_down_connection()
        if self._main_task is not None:
            try:
                await self._main_task
            except asyncio.CancelledError:
                pass

    async def send(self, env: Envelope, *, wait: bool = True) -> None:
        """Enqueue an envelope for transmission to the host."""
        await self._send_buffer.put(env, wait=wait)

    # ------------------------------------------------------------------
    # Extension API
    # ------------------------------------------------------------------

    def register_app_extension(
        self,
        namespace: str,
        handler: ExtensionHandler,
    ) -> None:
        """Register an APP extension handler for a namespace.

        Each namespace may have at most one client-side handler; re-registering
        raises :class:`ValueError`.
        """
        if namespace in self._app_extensions:
            raise ValueError(
                f"APP extension for namespace {namespace!r} already registered"
            )
        self._app_extensions[namespace] = handler

    def unregister_app_extension(self, namespace: str) -> bool:
        """Remove a registered APP extension. Returns whether one existed."""
        return self._app_extensions.pop(namespace, None) is not None

    def on_node_disconnect(self, callback: Callable[[str], None]) -> None:
        """Register a synchronous callback for host disconnection.

        The callback receives ``HOST_NODE_ID``. Exceptions are logged and
        suppressed so one listener cannot interrupt teardown.
        """
        self._disconnect_callbacks.append(callback)

    async def notify(
        self,
        *,
        to_node: str,
        namespace: str,
        type: str,
        body: Any = None,
    ) -> None:
        """Send a fire-and-forget APP message; no response expected."""
        await self.send(
            build_app_envelope(
                from_node=self._own_name,
                to_node=to_node,
                namespace=namespace,
                type=type,
                body=body,
            )
        )

    async def notify_over(
        self,
        link: int,
        *,
        to_node: str,
        namespace: str,
        type: str,
        body: Any = None,
    ) -> None:
        """Send a message over connection ``link`` or not at all.

        Raises :class:`LinkLostError` when that connection is gone. One that goes
        later can still take the message with it, which its number then tells.
        """
        if link == self.link != 0:
            env = build_app_envelope(
                from_node=self._own_name,
                to_node=to_node,
                namespace=namespace,
                type=type,
                body=body,
            )
            await self._send_buffer.put(_OverLink(env, link))
        if not link or link != self.link:
            raise LinkLostError(f"connection {link} to the host is gone")

    async def request(
        self,
        *,
        to_node: str,
        namespace: str,
        type: str,
        body: Any = None,
        timeout: float = DEFAULT_REQUEST_TIMEOUT_SECONDS,
    ) -> Any:
        """Send an APP message and await the response.

        Raises :class:`RequestTimeoutError` if no response arrives within
        ``timeout`` seconds, and a :class:`RequestEndedError` as soon as it is
        known that there will be none.
        """
        request_id = new_request_id()
        loop = asyncio.get_event_loop()
        future: asyncio.Future[Any] = loop.create_future()
        self._pending_requests[request_id] = future
        env = build_app_envelope(
            from_node=self._own_name,
            to_node=to_node,
            namespace=namespace,
            type=type,
            body=body,
            request_id=request_id,
        )
        _log.debug(
            "APP request outbound",
            to_node=to_node,
            namespace=namespace,
            msg_type=type,
            request_id=request_id,
        )
        try:
            await self.send(env)
            result = await asyncio.wait_for(future, timeout=timeout)
            _log.debug(
                "APP response received",
                from_node=to_node,
                namespace=namespace,
                msg_type=type,
                request_id=request_id,
            )
            return checked_reply(
                result, to_node=to_node, namespace=namespace, type=type
            )
        except asyncio.TimeoutError as exc:
            # wait_for routes RequestAbortedError here because it subclasses
            # TimeoutError; preserve the more specific teardown failure.
            if isinstance(exc, RequestTimeoutError):
                raise
            _log.warning(
                "client APP request timed out",
                to_node=to_node,
                namespace=namespace,
                msg_type=type,
                request_id=request_id,
                timeout=timeout,
            )
            raise RequestTimeoutError(
                f"no response for {namespace}/{type} (request_id={request_id})"
                f" within {timeout}s",
                node=to_node,
            ) from exc
        finally:
            self._pending_requests.pop(request_id, None)

    # ------------------------------------------------------------------
    # Main lifecycle loop
    # ------------------------------------------------------------------

    async def _main_loop(self) -> None:
        backoff = self._config.reconnect_initial_delay_seconds
        first_attempt = True
        reconnect_attempt = 0
        told = ""

        def is_new(reason: str) -> bool:
            """Whether there was no connection for another reason before."""
            nonlocal told
            before, told = told, reason
            return reason != before

        try:
            while not self._stopped:
                # Teardown tasks may set this event after cleanup; clear it for
                # every attempt so a new connection waits for its own failure.
                self._disconnect_event.clear()
                self._parted_by = None
                if await self._is_removed():
                    continue
                try:
                    await self._connect_once()
                    if reconnect_attempt > 0:
                        _log.info(
                            "lab client reconnected",
                            client_name=self._config.client_name,
                            attempts=reconnect_attempt,
                        )
                        reconnect_attempt = 0
                    told = ""
                    backoff = self._config.reconnect_initial_delay_seconds
                    if first_attempt:
                        first_attempt = False
                        self._first_connect_done.set()
                    self._on_change(LinkChange.CONNECTED, "")
                    await self._disconnect_event.wait()
                    if self._parted_by is not None:
                        raise self._error_of(self._parted_by)
                    self._on_change(LinkChange.LOST, "")
                    _log.info(
                        "lab client connection dropped; will reconnect",
                        client_name=self._config.client_name,
                    )
                except (
                    AuthFailedError,
                    BlockedError,
                    InvalidNameError,
                    NameConflictError,
                    ProtocolMismatchError,
                ) as exc:
                    # Later the host may take this worker again, with what it runs.
                    if is_new_refusal := is_new(str(exc)):
                        _log.error(
                            "the host refuses this worker",
                            client_name=self._config.client_name,
                            reason=type(exc).__name__,
                            detail=str(exc),
                            trying_on=not first_attempt,
                        )
                    if first_attempt:
                        self._first_connect_error = exc
                        self._first_connect_done.set()
                        return
                    if is_new_refusal:
                        self._on_change(LinkChange.NOT_YET, str(exc))
                except PartedError as exc:
                    if is_new(f"disconnected at {exc}"):
                        _log.info(
                            "the user disconnected this worker at the host",
                            client_name=self._config.client_name,
                            at=str(exc),
                        )
                        self._on_change(LinkChange.PARTED, str(exc))
                except RemovedError as exc:
                    _log.warning(
                        "the user removed this machine at the host",
                        client_name=self._config.client_name,
                        at=str(exc),
                    )
                    told = ""
                    self._on_change(LinkChange.REMOVED, str(exc))
                except HostNotReadyError as exc:
                    if is_new(str(exc)):
                        _log.warning(
                            "the host does not take this worker yet",
                            client_name=self._config.client_name,
                            detail=str(exc),
                        )
                        self._on_change(LinkChange.NOT_YET, str(exc))
                except (
                    ConnectionRefused,
                    OSError,
                    ConnectionClosed,
                    OtherHostError,
                ) as exc:
                    if is_new(str(exc)):
                        _log.warning("no connection to the host", reason=str(exc))
                        self._on_change(LinkChange.NOT_YET, str(exc))
                except Exception:
                    _log.exception("unexpected error in client main loop")
                if self._stopped:
                    break
                await self._tear_down_connection()
                reconnect_attempt += 1
                _log.debug(
                    "lab client reconnect attempt",
                    client_name=self._config.client_name,
                    attempt=reconnect_attempt,
                    backoff_seconds=backoff,
                )
                with suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(self._soon.wait(), backoff)
                self._soon.clear()
                backoff = min(
                    backoff * 2,
                    self._config.reconnect_max_delay_seconds,
                )
        finally:
            if first_attempt and not self._first_connect_done.is_set():
                self._first_connect_done.set()

    async def _pairing(self) -> "Joined | None":
        """The pairing as it is kept now."""
        return await asyncio.to_thread(self._joined.read) if self._joined else None

    async def _is_removed(self) -> bool:
        """Whether the host removed the pairing that is still kept; waits a moment then."""
        if not self._removed:
            return False
        joined = await self._pairing()
        if joined is not None and joined.id != self._removed:
            self._removed = ""
            return False
        with suppress(asyncio.TimeoutError):
            await asyncio.wait_for(self._soon.wait(), _LOOK_SECONDS)
        self._soon.clear()
        return True

    def _error_of(self, said: RejectPayload) -> ClientError:
        """What it means that the user parted from this worker at a known host."""
        by = said.detail or self._config.host_url
        if said.reason != "removed":
            return PartedError(by)
        self._removed = self._tried
        return RemovedError(by)

    async def _connect_once(self) -> None:
        joined = await self._pairing()
        if self._joined is not None and joined is None:
            raise ConnectionRefused("this machine is not paired any more")
        self._tried = joined.id if joined else ""
        url = line_of(joined.address) if joined else self._config.host_url
        conn = await self._transport.connect(url)
        self._connection = conn

        hello = HelloPayload(
            protocol_version=LAB_PROTOCOL_VERSION,
            framework_version=self._framework_version,
            client_name=self._config.client_name,
            token="" if joined else self._config.token,
            capabilities=self._config.capabilities,
            instance=self._instance,
            private=conn.is_private,
            machine=self._config.machine,
            now=time.time(),
            again=self._wants_back(),
            pairing=joined.id if joined else "",
            nonce=new_nonce() if joined else "",
        )
        try:
            await conn.send_frame(build_hello(hello).encode())
        except ConnectionClosed as exc:
            raise ConnectionClosed(f"hello send failed: {exc}") from exc
        _log.debug(
            "HELLO sent",
            client_name=self._config.client_name,
            protocol_version=LAB_PROTOCOL_VERSION,
        )

        env = await _handshake_answer(conn)
        if joined is not None:
            # What an unknown host says counts for nothing, a refusal neither.
            await answer_proof(conn, env, joined, hello.nonce, self._own_name)
            env = await _handshake_answer(conn)

        match env.kind:
            case EnvelopeKind.WELCOME:
                try:
                    welcome = parse_welcome(env)
                except ProtocolError as exc:
                    raise ClientError(f"invalid welcome: {exc}") from exc
                self._client_id = welcome.assigned_client_id
                self._link += 1
                self._connected_event.set()
                _log.info(
                    "lab client registered",
                    client_name=self._config.client_name,
                    assigned_client_id=welcome.assigned_client_id,
                    host_node_id=welcome.host_node_id,
                    host_protocol=welcome.protocol_version,
                    host_framework_version=welcome.framework_version,
                )
                if self._link == 1 and not conn.is_private:
                    _log.warning(
                        "connected without encryption: others on the network between "
                        "can read conversations and logins; wss:// prevents it",
                        host_url=self._config.host_url,
                    )
                self._read_task = asyncio.create_task(self._read_loop(conn))
                self._write_task = asyncio.create_task(self._write_loop(conn))
                self._heartbeat_task = asyncio.create_task(self._heartbeat_loop(conn))
                return
            case EnvelopeKind.CONTROL:
                try:
                    reject = parse_reject(env)
                except ProtocolError as exc:
                    raise ClientError(f"malformed control after Hello: {exc}") from exc
                await conn.close()
                self._connection = None
                match reject.reason:
                    case "auth_failed":
                        raise AuthFailedError(
                            "the host does not take this pass code: copy the line in "
                            "Settings, Machines again"
                        )
                    case "disconnected" | "removed":
                        raise self._error_of(reject)
                    case "not_yet":
                        raise HostNotReadyError(reject.detail or "not set up")
                    case "protocol_mismatch":
                        raise ProtocolMismatchError(
                            "the host is older than this machine: update "
                            "KohakuTerrarium on the host with `kt self-update`, start "
                            f"it again, and then this worker ({reject.detail})"
                        )
                    case "invalid_name":
                        raise InvalidNameError(reject.detail or "invalid name")
                    case "blocked":
                        raise BlockedError(
                            "this machine is blocked on the host; it can be "
                            "unblocked in Settings, Machines"
                        )
                    case "name_conflict":
                        raise NameConflictError(
                            "another machine is connected under this name: choose one "
                            "with --name"
                        )
                    case _:
                        raise ClientError(
                            f"host rejected: {reject.reason} ({reject.detail})"
                        )
            case _:
                raise ClientError(
                    f"unexpected envelope kind in handshake response: "
                    f"{env.kind.value}"
                )

    async def _tear_down_connection(self) -> None:
        self._connected_event.clear()
        # Drain stream consumers before failing requests. Listener failures must
        # not prevent the remaining teardown steps.
        for cb in list(self._disconnect_callbacks):
            try:
                cb(HOST_NODE_ID)
            except Exception:
                _log.exception(
                    "client disconnect callback raised",
                )
        # Fail requests immediately rather than awaiting their timeouts. Iterate
        # a snapshot because each request removes itself when resolved.
        aborted = 0
        for request_id, future in list(self._pending_requests.items()):
            if not future.done():
                future.set_exception(
                    RequestAbortedError(
                        f"host connection torn down before responding to "
                        f"request {request_id}"
                    )
                )
                aborted += 1
        if aborted:
            _log.info(
                "lab client aborted pending requests on tear-down",
                client_name=self._config.client_name,
                aborted_requests=aborted,
            )
        for task in (self._read_task, self._write_task, self._heartbeat_task):
            if task is not None and not task.done():
                task.cancel()
        if self._connection is not None:
            try:
                await self._connection.close()
            except Exception:
                pass
            self._connection = None
        for task in (self._read_task, self._write_task, self._heartbeat_task):
            if task is not None:
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass
        self._read_task = None
        self._write_task = None
        self._heartbeat_task = None

    # ------------------------------------------------------------------
    # Per-connection loops
    # ------------------------------------------------------------------

    async def _read_loop(self, conn: Connection) -> None:
        try:
            while not self._stopped:
                try:
                    raw = await conn.recv_frame()
                except ConnectionClosed:
                    break
                try:
                    env = Envelope.decode(raw)
                except EnvelopeDecodeError as exc:
                    _log.warning("client got malformed envelope: %s", exc)
                    continue
                if (said := _parting(env)) is not None:
                    self._parted_by = said
                    break
                await self._dispatch_inbound(env)
        except asyncio.CancelledError:
            pass
        except Exception:
            _log.exception(
                "client read loop crashed for %s",
                self._config.client_name,
            )
        finally:
            self._disconnect_event.set()

    async def _write_loop(self, conn: Connection) -> None:
        try:
            while not self._stopped:
                env = await self._send_buffer.get()
                if isinstance(env, _OverLink):
                    if env.link != self._link:
                        continue
                    env = env.env
                try:
                    await conn.send_frame(env.encode())
                except ConnectionClosed:
                    break
        except asyncio.CancelledError:
            pass
        except Exception:
            _log.exception(
                "client write loop crashed for %s",
                self._config.client_name,
            )
        finally:
            self._disconnect_event.set()

    async def _heartbeat_loop(self, conn: Connection) -> None:
        interval = self._config.heartbeat_interval_seconds
        _log.info(
            "heartbeat loop started",
            client_name=self._config.client_name,
            interval_seconds=interval,
        )
        try:
            while not self._stopped:
                await asyncio.sleep(until_next(interval))
                if self._client_id is None:
                    continue
                heartbeat = Envelope(
                    from_node=self._client_id,
                    to_node=HOST_NODE_ID,
                    kind=EnvelopeKind.HEARTBEAT,
                    stream_id=0,
                    seq=0,
                    payload=pack_heartbeat(time.time()),
                )
                try:
                    await conn.send_frame(heartbeat.encode())
                    _log.debug("heartbeat sent", client_name=self._config.client_name)
                except ConnectionClosed:
                    break
        except asyncio.CancelledError:
            pass
        finally:
            _log.debug(
                "heartbeat loop stopped",
                client_name=self._config.client_name,
            )

    async def _dispatch_inbound(self, env: Envelope) -> None:
        # APP-specific handling resolves requests or invokes extensions before
        # generic handlers receive the same envelope for raw observation.
        if env.kind is EnvelopeKind.APP:
            await self._handle_app(env)
        for handler in list(self._inbound_handlers):
            try:
                await handler(env)
            except Exception:
                _log.exception("inbound handler raised")

    async def _handle_app(self, env: Envelope) -> None:
        try:
            msg = parse_app_envelope(env)
        except AppMessageError as exc:
            _log.warning("client got malformed APP envelope: %s", exc)
            return
        if msg.in_reply_to is not None:
            future = self._pending_requests.get(msg.in_reply_to)
            if future is not None and not future.done():
                future.set_result(msg.body)
            return
        handler = self._app_extensions.get(msg.namespace)
        if handler is None:
            _log.debug(
                "no extension registered for APP namespace %r (type %r)",
                msg.namespace,
                msg.type,
            )
            if msg.request_id is None:
                return
            handler = answer_not_available
        _log.debug(
            "APP request received for handler",
            from_node=msg.sender_node,
            namespace=msg.namespace,
            msg_type=msg.type,
            request_id=msg.request_id,
        )
        # Run handlers separately so the read loop can resolve responses to
        # nested requests made by a handler; awaiting here would deadlock.
        asyncio.create_task(
            self._run_handler_and_reply(msg, handler),
            name=f"app_handler_{msg.namespace}_{msg.type}",
        )

    async def _run_handler_and_reply(
        self,
        msg: Any,
        handler: Any,
    ) -> None:
        """Run an APP handler and reply with its result, or that it failed."""
        try:
            result = await handler(msg)
            if msg.request_id is None or result is None:
                return
            reply = build_reply(msg, from_node=self._own_name, body=result)
        except Exception:
            _log.exception(
                "APP extension for %r raised handling %r",
                msg.namespace,
                msg.type,
            )
            if msg.request_id is None:
                return
            reply = build_reply(
                msg,
                from_node=self._own_name,
                body=handler_failed(msg),
            )
        await self.send(reply)


__all__ = [
    "AuthFailedError",
    "BlockedError",
    "ClientConnector",
    "ClientError",
    "HostNotReadyError",
    "InvalidNameError",
    "NameConflictError",
    "PartedError",
    "ProtocolMismatchError",
    "RemovedError",
    "RequestAbortedError",
    "OperationUnknownError",
    "RequestEndedError",
    "RequestFailedError",
    "RequestRefusedError",
    "LinkLostError",
    "NodeStartingError",
    "RequestTimeoutError",
    "ServiceNotAvailableError",
    "checked_reply",
]
