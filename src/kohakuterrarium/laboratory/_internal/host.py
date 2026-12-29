"""Host client connections and route Laboratory protocol envelopes.

The engine owns membership and address registries, isolates each client's
I/O in dedicated tasks, and reaps clients that miss heartbeats. Host-bound
CONTROL and APP envelopes are dispatched locally; other routable envelopes
are resolved to creatures, channel listeners, or client IDs.
"""

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.laboratory.config import (
    DEFAULT_REQUEST_TIMEOUT_SECONDS,
    HostConfig,
)
from kohakuterrarium.laboratory._internal.addressing import AddressDirectory
from kohakuterrarium.laboratory._internal.app.app import (
    AppMessage,
    AppMessageError,
    ExtensionHandler,
    answer_not_available,
    build_app_envelope,
    build_reply,
    error_body,
    handler_failed,
    new_request_id,
    parse_app_envelope,
)
from kohakuterrarium.laboratory._internal.app.expected import Expected
from kohakuterrarium.laboratory._internal.app.rights import (
    SENT_AGAIN,
    Ask,
    OpenRequest,
    WorkerRights,
)
from kohakuterrarium.laboratory._internal.auth import TokenAuth
from kohakuterrarium.laboratory._internal.client import (
    NodeStartingError,
    OperationUnknownError,
    RequestAbortedError,
    RequestTimeoutError,
    checked_reply,
)
from kohakuterrarium.laboratory._internal.backpressure import (
    BackpressureError,
    BoundedSendBuffer,
)
from kohakuterrarium.laboratory._internal.blocked import BlockedMachines
from kohakuterrarium.laboratory._internal.clocks import ClockOf
from kohakuterrarium.laboratory._internal.control import (
    ControlError,
    parse_control,
)
from kohakuterrarium.laboratory._internal.envelope import (
    Envelope,
    EnvelopeDecodeError,
    EnvelopeKind,
)
from kohakuterrarium.laboratory._internal.handshake import (
    read_hello,
    refuse,
    refuse_disconnected,
    refuse_newer,
    refuse_token,
    tell_parted,
)
from kohakuterrarium.laboratory._internal.membership import Membership
from kohakuterrarium.laboratory._internal.parted import NamedMachines
from kohakuterrarium.laboratory._internal.protocol import (
    HOST_NODE_ID,
    LAB_PROTOCOL_VERSION,
    HelloPayload,
    WelcomePayload,
    build_welcome,
    heartbeat_time,
    host_can_serve,
    is_node_name,
    may_answer,
    stays_off,
    too_old,
)
from kohakuterrarium.laboratory._internal.transport.base import (
    Connection,
    ConnectionClosed,
    Server,
    Transport,
)
from kohakuterrarium.utils.timing.clock import awake
from kohakuterrarium.utils.logging import get_logger

# Custom CONTROL handlers receive the sender, envelope, and fields without the
# discriminator key.
ControlHandler = Callable[
    ["ConnectedClient", Envelope, dict[str, Any]], Awaitable[None]
]

_log = get_logger(__name__)

LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1", "[::1]")

# Heartbeats a node may be late before reads do not wait for it any more.
_SILENT_AFTER_HEARTBEATS = 1.5
# How long a client may take to hear that it is disconnected.
_TELL_SECONDS = 2.0

# How many open requests to other clients are remembered for each client.
MAX_FORWARDED_REQUESTS = 1024


@dataclass
class ConnectedClient:
    """Per-client state held by the host."""

    client_id: str
    connection: Connection
    capabilities: tuple[str, ...]
    send_buffer: BoundedSendBuffer
    read_task: asyncio.Task | None = None
    write_task: asyncio.Task | None = None
    is_disconnecting: bool = False
    # Random key of its process, or of this connection when it sent none.
    instance: str = field(default_factory=new_request_id)
    # The id of its computer, empty when it sent none.
    machine: str = ""
    # The pairing it proved, empty for one that came with a token.
    pairing: str = ""
    # Its laboratory version, and its KohakuTerrarium version when it sent one.
    lab_version: str = ""
    kt_version: str = ""
    # Whether nobody on the network between can read what is sent.
    is_private: bool = True
    clock: ClockOf = field(default_factory=ClockOf)
    # Its requests to other clients without a reply yet: request id to client.
    forwarded: dict[str, str] = field(default_factory=dict)
    # Requests to it that are sent again when it is silent, with who asked, and the
    # task that tells them.
    sent_again: dict[str, "ConnectedClient"] = field(default_factory=dict)
    silence_task: asyncio.Task | None = None


class HostEngine:
    """Accept Laboratory clients and route their protocol envelopes."""

    def __init__(
        self,
        config: HostConfig,
        transport: Transport,
        *,
        framework_version: str = "",
    ) -> None:
        self._config = config
        self._transport = transport
        self._framework_version = framework_version
        self._auth = TokenAuth(config.token)
        self.blocked = BlockedMachines()
        # Those the user disconnected, which stay off, and those taken off the list of
        # machines until they join again.
        self.parted = NamedMachines()
        self.unlisted = NamedMachines()
        # Those that joined with the pass code that is good now.
        self.knows_code = NamedMachines()
        # Every name that a machine had here, with the machine that had it last.
        self.names = NamedMachines()
        self._membership = Membership(
            heartbeat_timeout_seconds=config.heartbeat_timeout_seconds
        )
        self._addressing = AddressDirectory()
        self._clients: dict[str, ConnectedClient] = {}
        # Machines whose laboratory is newer, by name, with their KohakuTerrarium version.
        self._newer: dict[str, str] = {}
        # Names in a handshake that is not finished.
        self._joining: set[str] = set()
        # Connections their process replaced, on their way to be closed.
        self._closing: set[asyncio.Task] = set()
        # Notifications of the host to itself that are being handled.
        self._serving_self: set[asyncio.Task] = set()
        self.rights = WorkerRights()
        # Waits for the node process of this computer, when it has one.
        self._own_node_comes: Callable[[], Awaitable[None]] | None = None
        self._own_node_joined = asyncio.Event()
        self._own_node_closes: Callable[[], bool] = lambda: False
        self._server: Server | None = None
        self._accept_task: asyncio.Task | None = None
        self._reaper_task: asyncio.Task | None = None
        self._stopped = False
        self._reaper_interval_seconds = min(5.0, config.heartbeat_timeout_seconds / 2.0)
        self._control_handlers: dict[str, ControlHandler] = {}
        self._app_extensions: dict[str, ExtensionHandler] = {}
        # Pair pending requests with targets so disconnects fail them immediately.
        self._pending_requests: dict[str, asyncio.Future] = {}
        self._pending_request_targets: dict[str, str] = {}
        self._pending_asks: dict[str, OpenRequest] = {}
        # What clients still work on after they answered, by handle key.
        self._expected: dict[str, Expected] = {}
        # Disconnect callbacks unblock consumers waiting on departed producers.
        self._disconnect_callbacks: list[Callable[[str], None]] = []

    @property
    def is_running(self) -> bool:
        return self._reaper_task is not None and not self._stopped

    @property
    def is_listening(self) -> bool:
        """Whether other machines can connect."""
        return self._server is not None and not self._stopped

    async def start(self, *, listen: bool = True) -> None:
        """Start; without ``listen`` only what :meth:`accept` is given connects."""
        if self._reaper_task is not None:
            raise RuntimeError("HostEngine already started")
        if listen:
            await self._listen()
        self._reaper_task = asyncio.create_task(self._reaper_loop())

    async def _listen(self) -> None:
        bind_host = self._config.bind_host
        if (
            self._auth.is_disabled
            and getattr(self._transport, "crosses_machines", True)
            and bind_host not in LOOPBACK_HOSTS
        ):
            _log.warning(
                "no token: listening on this machine only", asked_for=bind_host
            )
            bind_host = LOOPBACK_HOSTS[0]
        bind_addr = f"{bind_host}:{self._config.bind_port}"
        self._server = await self._transport.serve(bind_addr)
        self._accept_task = asyncio.create_task(self._accept_loop())
        _log.info(
            "lab host engine started",
            bind_addr=bind_addr,
            token_source="configured" if self._config.token else "none",
            heartbeat_timeout=self._config.heartbeat_timeout_seconds,
        )

    async def stop(self) -> None:
        if self._stopped:
            return
        self._stopped = True
        _log.info(
            "lab host engine stopping",
            connected_clients=len(self._clients),
            pending_requests=len(self._pending_requests),
        )
        if self._reaper_task is not None:
            self._reaper_task.cancel()
        if self._server is not None:
            await self._server.close()
        if self._accept_task is not None:
            await self._accept_task
        for client in list(self._clients.values()):
            await self._disconnect_client(client, reason="host stopped")
        for closing in self._closing:
            closing.cancel()
        # Fail requests whose targets disappeared before client teardown began.
        for request_id, future in list(self._pending_requests.items()):
            if not future.done():
                future.set_exception(
                    RequestAbortedError("host stopped before request completed")
                )
        if self._reaper_task is not None:
            try:
                await self._reaper_task
            except asyncio.CancelledError:
                pass
        self._membership.close_subscribers()

    def alive_clients(self) -> set[str]:
        return self._membership.alive()

    def client_capabilities(self, client_id: str) -> tuple[str, ...] | None:
        return self._membership.capabilities(client_id)

    @property
    def membership(self) -> Membership:
        return self._membership

    def set_token(self, token: str) -> None:
        """Ask for ``token`` from now on; connected clients stay."""
        if not token:
            raise ValueError("the token of a running host cannot be empty")
        self._auth = TokenAuth(token)

    def open_requests(self, node_id: str) -> list[OpenRequest]:
        """The requests of the host that ``node_id`` has not answered yet."""
        return [
            self._pending_asks[request_id]
            for request_id, target in self._pending_request_targets.items()
            if target == node_id
        ] + [one.request for one in self._expected.values() if one.node_id == node_id]

    def expect(
        self, node_id: str, namespace: str, type: str, body: Any, *, within: float
    ) -> Expected:
        """Count a request as open although ``node_id`` answered it, as a job does.

        Ends with ``close()``, with the connection of the node, or after ``within``
        seconds.
        """
        if node_id not in self._clients:
            raise KeyError(f"unknown client {node_id!r}")
        request = OpenRequest(new_request_id(), namespace, type, body)
        expected = Expected(node_id, request, self._expected)
        expected.end_after(within)
        return expected

    def is_open(self, request_id: str) -> bool:
        """Whether a request of the host still waits for its answer."""
        return request_id in self._pending_asks or request_id in self._expected

    def client_instance(self, node_id: str) -> str | None:
        """The key of the process behind a connected client; None when unknown."""
        client = self._clients.get(node_id)
        return client.instance if client is not None else None

    def client_versions(self, node_id: str) -> tuple[str, str]:
        """The laboratory and KohakuTerrarium version of a client, empty when unknown."""
        client = self._clients.get(node_id)
        return (client.lab_version, client.kt_version) if client else ("", "")

    def clock_ahead(self, node_id: str) -> float:
        """Seconds that the clock of a client is ahead of the one here, negative when it
        is behind; 0 when it is right or not known."""
        client = self._clients.get(node_id)
        return client.clock.ahead if client else 0.0

    def newer_machines(self) -> dict[str, str]:
        """The machines that cannot join until this one is updated, with their version."""
        return dict(self._newer)

    def unencrypted_clients(self) -> list[str]:
        """The connected clients whose messages others on the network can read."""
        return sorted(
            name for name, client in self._clients.items() if not client.is_private
        )

    async def part_client(self, client_id: str) -> bool:
        """Disconnect a client because the user says so; ``KeyError`` for an unknown one.

        It stays off, over restarts of both sides, until the user of either computer
        wants it back. False for one that is too old for that and joins again.
        """
        client = self._clients[client_id]
        stays = stays_off(client.lab_version)
        if stays:
            self.parted.add(client_id, client.machine)
            await self._tell_parted(client, "disconnected")
        await self._disconnect_client(client, reason="operator-disconnect")
        return stays

    @staticmethod
    async def _tell_parted(client: ConnectedClient, reason: str) -> None:
        with suppress(ConnectionClosed, asyncio.TimeoutError):
            telling = tell_parted(client.connection, client.client_id, reason)
            await asyncio.wait_for(telling, _TELL_SECONDS)

    def paired_clients(self) -> dict[str, str]:
        """The connected clients with a pairing: its id to the name of the client."""
        return {one.pairing: n for n, one in self._clients.items() if one.pairing}

    async def remove_paired(self, pairing: str) -> None:
        """Part from the client of a pairing that is over, if it is connected."""
        for client in [c for c in self._clients.values() if c.pairing == pairing]:
            await self._tell_parted(client, "removed")
            await self._disconnect_client(client, reason="pairing removed")

    def take_back(self, client_id: str) -> bool:
        """Let a client that was disconnected join at its next try; False for another."""
        return self.parted.remove(client_id)

    async def block_client(self, client_id: str) -> None:
        """Part from the client ``client_id``, and keep its computer out."""
        client = self._clients.get(client_id)
        machine = client.machine if client else ""
        self.blocked.add(client_id, machine)
        out = [client] if client else []
        for other in list(self._clients.values()):
            if machine and other.machine == machine and other is not client:
                self.blocked.add(other.client_id, machine)
                out.append(other)
        for one in out:
            await self._disconnect_client(one, reason="operator-block")

    def unblock_client(self, client_id: str) -> None:
        self.blocked.remove(client_id)

    def blocked_clients(self) -> set[str]:
        return self.blocked.names()

    @property
    def addressing(self) -> AddressDirectory:
        return self._addressing

    def register_control_handler(
        self,
        control_type: str,
        handler: ControlHandler,
    ) -> None:
        """Register one handler for a non-built-in CONTROL discriminator."""
        if control_type in _BUILTIN_CONTROL_TYPES:
            raise ValueError(f"cannot override built-in CONTROL type {control_type!r}")
        if control_type in self._control_handlers:
            raise ValueError(f"CONTROL handler for {control_type!r} already registered")
        self._control_handlers[control_type] = handler

    def register_app_extension(
        self,
        namespace: str,
        handler: ExtensionHandler,
    ) -> None:
        """Register the sole host-side APP handler for a namespace."""
        if namespace in self._app_extensions:
            raise ValueError(
                f"APP extension for namespace {namespace!r} already registered"
            )
        self._app_extensions[namespace] = handler

    def unregister_app_extension(self, namespace: str) -> bool:
        """Remove an APP extension. Returns whether one was registered."""
        return self._app_extensions.pop(namespace, None) is not None

    def unregister_control_handler(self, control_type: str) -> bool:
        """Remove a registered CONTROL handler. Returns whether one existed."""
        return self._control_handlers.pop(control_type, None) is not None

    @property
    def has_own_node(self) -> bool:
        """Whether the node process of this computer is connected."""
        return HOST_NODE_ID in self._clients

    def expect_own_node(
        self,
        comes: Callable[[], Awaitable[None]],
        closes: Callable[[], bool] = lambda: False,
    ) -> None:
        """Pass on what the host does not serve to a node process of this computer.

        ``comes`` waits until that process is connected, or raises when it will not
        be. Requests of the host wait for it; for a worker it counts as not connected.
        While ``closes`` says so, they wait although one is connected.
        """
        self._own_node_comes = comes
        self._own_node_closes = closes

    async def own_node_joined(self) -> None:
        """Wait until the node process of this computer is connected."""
        await self._own_node_joined.wait()

    def silence_of_own_node(self) -> float:
        """Seconds since the node process sent something; 0 while it is away."""
        client = self._clients.get(HOST_NODE_ID)
        if client is None or not client.connection.heard_at:
            return 0.0
        return awake() - client.connection.heard_at

    def _is_served_here(self, to_node: str, namespace: str) -> bool:
        """Whether this process answers, and not the node process of this computer."""
        if to_node != HOST_NODE_ID:
            return False
        return namespace in self._app_extensions or self._own_node_comes is None

    async def _own_node_is_there(self, within: float) -> None:
        """Wait for the node process of this computer, which may be starting."""
        try:
            await asyncio.wait_for(self._own_node_comes(), within)
        except asyncio.TimeoutError as exc:
            raise NodeStartingError(
                f"the node of this computer did not start within {within}s",
                node=HOST_NODE_ID,
            ) from exc

    def on_node_disconnect(self, callback: Callable[[str], None]) -> None:
        """Register a synchronous, best-effort client-disconnect callback."""
        self._disconnect_callbacks.append(callback)

    async def notify(
        self,
        *,
        to_node: str,
        namespace: str,
        type: str,
        body: Any = None,
        past_host: bool = False,
    ) -> None:
        """Send an APP notification to a connected client, or to the host itself.

        ``past_host`` is the one of :meth:`request`.
        """
        if not past_host and self._is_served_here(to_node, namespace):
            message = AppMessage(namespace, type, body, HOST_NODE_ID, None, None)
            serving = asyncio.create_task(self._serve_self(message))
            self._serving_self.add(serving)
            serving.add_done_callback(self._serving_self.discard)
            return
        if to_node not in self._clients:
            raise KeyError(f"unknown client {to_node!r}")
        env = build_app_envelope(
            from_node=HOST_NODE_ID,
            to_node=to_node,
            namespace=namespace,
            type=type,
            body=body,
        )
        await self._route_send(env)

    async def request(
        self,
        *,
        to_node: str,
        namespace: str,
        type: str,
        body: Any = None,
        timeout: float = DEFAULT_REQUEST_TIMEOUT_SECONDS,
        past_host: bool = False,
    ) -> Any:
        """Send a host-originated APP request and await its response.

        Raises as :meth:`ClientConnector.request` does, and ``KeyError`` for a
        node that is not connected. A request to the host itself is served in place
        when it has the namespace, else by the node process of this computer;
        ``past_host`` asks that process in any case.
        """
        if not past_host and self._is_served_here(to_node, namespace):
            message = AppMessage(
                namespace, type, body, HOST_NODE_ID, new_request_id(), None
            )
            try:
                reply = await asyncio.wait_for(self._serve_self(message), timeout)
            except asyncio.TimeoutError as exc:
                raise RequestTimeoutError(
                    f"{namespace}/{type} took longer than {timeout}s", node=to_node
                ) from exc
            return checked_reply(reply, to_node=to_node, namespace=namespace, type=type)
        if to_node == HOST_NODE_ID and (
            not self.has_own_node or self._own_node_closes()
        ):
            await self._own_node_is_there(timeout)
        if to_node not in self._clients:
            raise KeyError(f"unknown client {to_node!r}")
        if not may_answer(self.lab_version_of(to_node), namespace):
            raise OperationUnknownError(too_old(to_node))
        request_id = new_request_id()
        loop = asyncio.get_event_loop()
        future: asyncio.Future = loop.create_future()
        self._pending_requests[request_id] = future
        self._pending_request_targets[request_id] = to_node
        self._pending_asks[request_id] = OpenRequest(request_id, namespace, type, body)
        env = build_app_envelope(
            from_node=HOST_NODE_ID,
            to_node=to_node,
            namespace=namespace,
            type=type,
            body=body,
            request_id=request_id,
        )
        try:
            await self._route_send(env)
            reply = await asyncio.wait_for(future, timeout=timeout)
            return checked_reply(reply, to_node=to_node, namespace=namespace, type=type)
        except asyncio.TimeoutError as exc:
            # Preserve aborted-request subtypes caught through TimeoutError.
            if isinstance(exc, RequestTimeoutError):
                raise
            _log.warning(
                "host APP request timed out",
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
            self._pending_request_targets.pop(request_id, None)
            self._pending_asks.pop(request_id, None)

    async def _serve_self(self, msg: AppMessage) -> Any:
        """The answer of the host's own extension, without a connection between."""
        handler = self._app_extensions.get(msg.namespace, answer_not_available)
        try:
            return await handler(msg)
        except Exception:
            _log.exception(
                "APP extension for %r raised handling %r", msg.namespace, msg.type
            )
            return handler_failed(msg)

    def lab_version_of(self, node_id: str) -> str:
        """The laboratory version of a connected client, empty for any other."""
        client = self._clients.get(node_id)
        return client.lab_version if client is not None else ""

    def patience_with(self, node_id: str) -> float:
        """Seconds until a node counts as silent when nothing more comes from it.

        That is one and a half heartbeats after it was heard last.
        """
        limit = self._config.heartbeat_interval_seconds * _SILENT_AFTER_HEARTBEATS
        self._note_heard(node_id)
        info = self._membership.info(node_id)
        if info is None:
            return limit
        return info.last_heartbeat + limit - awake()

    def _note_heard(self, node_id: str) -> None:
        """Count whatever came from a node last, also part of a message, as a sign."""
        client = self._clients.get(node_id)
        info = self._membership.info(node_id)
        if client is None or info is None:
            return
        if client.connection.heard_at > info.last_heartbeat:
            self._membership.heartbeat(node_id, now=client.connection.heard_at)

    async def _accept_loop(self) -> None:
        assert self._server is not None
        try:
            async for conn in self._server.connections():
                asyncio.create_task(self._handle_new_connection(conn))
        except asyncio.CancelledError:
            pass
        except Exception:
            _log.exception("accept loop crashed")

    async def _handle_new_connection(self, conn: Connection) -> None:
        try:
            _log.debug("new connection accepted; starting handshake")
            hello = await read_hello(conn)
            if hello is None:
                return
            if self._auth.validate_hello(hello):
                await self.accept(conn, hello)
            else:
                await refuse_token(conn, hello)
        except Exception:
            _log.exception("new connection handler failed")
            try:
                await conn.close()
            except Exception:
                pass

    async def accept(
        self, conn: Connection, hello: HelloPayload, *, pairing: str = ""
    ) -> None:
        """Let a client join whose token, or whose ``pairing``, was checked, or refuse
        its name."""
        if not pairing:
            self.note_code(hello)
        if not await self._may_join(conn, hello, pairing):
            return
        await self._let_in(conn, hello, pairing)

    def note_code(self, hello: HelloPayload) -> None:
        """Know that this machine has the pass code."""
        # By its id where it has one: two of the same name are two.
        known = hello.machine or hello.client_name
        if known not in self.knows_code.since():
            self.knows_code.add(known, hello.machine)

    def code_changed(self) -> None:
        """There is a new pass code, which only the machines that are here get to know."""
        self.knows_code.keep_only(
            {one.machine or n for n, one in self._clients.items() if not one.pairing}
        )

    async def accept_own_node(self, conn: Connection, hello: HelloPayload) -> None:
        """Let the node process of this computer in, whose token was checked.

        It is no member of the laboratory: it has the name of the host, and being
        busy never parts it from the host.
        """
        if hello.client_name != HOST_NODE_ID:
            raise ValueError("the node of this computer has the name of the host")
        if (old := self._clients.get(HOST_NODE_ID)) is not None:
            await self._disconnect_client(old, reason="its process connected again")
        await self._let_in(conn, hello)

    async def _let_in(
        self, conn: Connection, hello: HelloPayload, pairing: str = ""
    ) -> None:
        self._joining.add(hello.client_name)
        try:
            await self._welcome(conn, hello, pairing)
        finally:
            self._joining.discard(hello.client_name)

    async def _may_join(
        self, conn: Connection, hello: HelloPayload, pairing: str
    ) -> bool:
        """Whether a client fits this host and its name is free; refuses it otherwise.

        Nothing is awaited between the last check and the return, so the caller
        can take the name before another connection does.
        """
        client_id = hello.client_name
        # The id of its computer is what a machine says; the name of a pairing is proven.
        machine = "" if pairing else hello.machine
        if not is_node_name(client_id):
            _log.warning("rejecting client: invalid name", client_name=client_id)
            await refuse(
                conn,
                hello,
                reason="invalid_name",
                detail=(
                    f"{client_id!r} cannot be the name of a worker: a name is not "
                    "empty and does not begin with '_'"
                ),
            )
            return False
        if self.blocked.blocks(client_id, machine) or (
            pairing and self.blocked.blocks(client_id, hello.machine)
        ):
            _log.warning("rejecting client: blocked", client_name=client_id)
            await refuse(
                conn,
                hello,
                reason="blocked",
                detail=f"the machine of {client_id!r} is blocked by operator policy",
            )
            return False
        if self.parted.holds(client_id, machine):
            if stays_off(hello.protocol_version) and not hello.again:
                await refuse_disconnected(conn, hello)
                return False
            self.parted.remove(client_id)
        if not host_can_serve(hello.protocol_version):
            self._newer[client_id] = hello.framework_version
            await refuse_newer(conn, hello)
            return False
        # The process that has the name connects again: its old connection is dead.
        while (
            hello.instance
            and (old := self._clients.get(client_id)) is not None
            and old.instance == hello.instance
        ):
            await self._evict_client(old, reason="its process connected again")
            closing = asyncio.create_task(self._close_client(old))
            self._closing.add(closing)
            closing.add_done_callback(self._closing.discard)
        if client_id in self._clients or client_id in self._joining:
            _log.warning("rejecting client: name conflict", client_name=client_id)
            await refuse(
                conn,
                hello,
                reason="name_conflict",
                detail=f"client name {client_id!r} already connected",
            )
            return False
        return True

    async def _welcome(
        self, conn: Connection, hello: HelloPayload, pairing: str
    ) -> None:
        """Send the Welcome and register the client."""
        client_id = hello.client_name
        conn.trust()
        welcome = WelcomePayload(
            protocol_version=LAB_PROTOCOL_VERSION,
            framework_version=self._framework_version,
            host_node_id=HOST_NODE_ID,
            assigned_client_id=client_id,
            supported_verbs=("send", "broadcast"),
            cluster_info={
                "nodes": sorted(self._membership.alive() | {HOST_NODE_ID}),
            },
        )
        try:
            await conn.send_frame(build_welcome(welcome, to_node=client_id).encode())
        except ConnectionClosed:
            _log.warning("welcome send failed: closed", client_name=client_id)
            return

        _log.debug("WELCOME sent", client_name=client_id)
        client = ConnectedClient(
            client_id=client_id,
            connection=conn,
            capabilities=hello.capabilities,
            lab_version=hello.protocol_version,
            kt_version=hello.framework_version,
            is_private=conn.is_private if hello.private is None else hello.private,
            send_buffer=BoundedSendBuffer(
                maxsize=self._config.backpressure_buffer_size
            ),
            machine=hello.machine,
            pairing=pairing,
        )
        if hello.instance:
            client.instance = hello.instance
        client.clock.said(hello.now)
        self._clients[client.client_id] = client
        self._newer.pop(client_id, None)
        self.unlisted.remove(client_id)
        if client_id != HOST_NODE_ID and self.names.had_by(client_id) != hello.machine:
            self.names.add(client_id, hello.machine)
        if client_id == HOST_NODE_ID:
            self._own_node_joined.set()
        is_new = client_id != HOST_NODE_ID and self._membership.join(
            client.client_id,
            client.capabilities,
            now=awake(),
        )
        client.read_task = asyncio.create_task(self._client_read_loop(client))
        client.write_task = asyncio.create_task(self._client_write_loop(client))
        _log.info(
            "client registered",
            client_name=client.client_id,
            capabilities=list(client.capabilities),
            first_join=is_new,
            connected_count=len(self._clients),
        )
        if is_new and not client.is_private:
            _log.warning(
                "a worker is connected without encryption", client_name=client_id
            )

    async def _client_read_loop(self, client: ConnectedClient) -> None:
        try:
            while not client.is_disconnecting:
                try:
                    raw = await client.connection.recv_frame()
                except ConnectionClosed:
                    break
                try:
                    env = Envelope.decode(raw)
                except EnvelopeDecodeError as exc:
                    _log.warning(
                        "client %s sent malformed envelope: %s",
                        client.client_id,
                        exc,
                    )
                    continue
                await self._route_envelope(client, env)
        except Exception:
            _log.exception(
                "host read loop crashed for client %s",
                client.client_id,
            )
        finally:
            await self._disconnect_client(client, reason="read loop ended")

    async def _client_write_loop(self, client: ConnectedClient) -> None:
        try:
            while not client.is_disconnecting:
                env = await client.send_buffer.get()
                try:
                    await client.connection.send_frame(env.encode())
                except ConnectionClosed:
                    break
        except asyncio.CancelledError:
            pass
        except Exception:
            _log.exception(
                "host write loop crashed for client %s",
                client.client_id,
            )

    async def _disconnect_client(
        self,
        client: ConnectedClient,
        *,
        reason: str,
    ) -> None:
        if await self._evict_client(client, reason=reason):
            await self._close_client(client)

    async def _evict_client(self, client: ConnectedClient, *, reason: str) -> bool:
        """Free the name of a client and end its requests; False when that was done."""
        if client.is_disconnecting:
            return False
        client.is_disconnecting = True
        if client.silence_task is not None:
            client.silence_task.cancel()
        # Evict registries first so immediate reconnects can reuse the client ID.
        self._addressing.evict_node(client.client_id)
        self._membership.leave(client.client_id)
        self._clients.pop(client.client_id, None)
        if client.client_id == HOST_NODE_ID:
            self._own_node_joined.clear()
        # Notify consumers before failing requests; callback faults must not stop cleanup.
        for cb in list(self._disconnect_callbacks):
            try:
                cb(client.client_id)
            except Exception:
                _log.exception(
                    "disconnect callback raised for client %s",
                    client.client_id,
                )
        for expected in list(self._expected.values()):
            if expected.node_id == client.client_id:
                expected.close()
        # Iterate a snapshot because each resumed request removes its own entries.
        aborted = 0
        for request_id, target in list(self._pending_request_targets.items()):
            if target != client.client_id:
                continue
            future = self._pending_requests.get(request_id)
            if future is not None and not future.done():
                future.set_exception(
                    RequestAbortedError(
                        f"client {client.client_id!r} disconnected before "
                        f"responding to request {request_id}",
                        node=client.client_id,
                    )
                )
                aborted += 1
        for asker in list(self._clients.values()):
            for request_id, target in list(asker.forwarded.items()):
                if target == client.client_id:
                    del asker.forwarded[request_id]
                    await self._answer_unserved(asker, request_id, "not_connected")
        _log.info(
            "client disconnected",
            client_name=client.client_id,
            reason=reason,
            aborted_requests=aborted,
            remaining_clients=len(self._clients),
        )
        return True

    async def _close_client(self, client: ConnectedClient) -> None:
        """Close the connection of an evicted client, which a dead one takes long for."""
        if client.write_task is not None:
            client.write_task.cancel()
        try:
            await client.connection.close()
        except Exception:
            pass
        if client.write_task is not None:
            try:
                await client.write_task
            except (asyncio.CancelledError, Exception):
                pass

    async def _route_envelope(
        self,
        sender: ConnectedClient,
        env: Envelope,
    ) -> None:
        if env.from_node != sender.client_id:
            _log.warning(
                "Dropping envelope with forged source identity",
                authenticated_peer=sender.client_id,
                claimed_source=env.from_node,
                target=env.to_node,
            )
            return
        match env.kind:
            case EnvelopeKind.HEARTBEAT:
                self._membership.heartbeat(sender.client_id, now=awake())
                sender.clock.said(heartbeat_time(env.payload))
            case EnvelopeKind.HELLO | EnvelopeKind.WELCOME:
                _log.warning(
                    "client %s sent unexpected %s after handshake",
                    sender.client_id,
                    env.kind.value,
                )
            case EnvelopeKind.CONTROL:
                if env.to_node == HOST_NODE_ID:
                    await self._handle_control(sender, env)
                else:
                    _log.warning(
                        "refused CONTROL from a client to another",
                        client_name=sender.client_id,
                        target=env.to_node,
                    )
            case EnvelopeKind.APP:
                await self._route_app(sender, env)
            case EnvelopeKind.BROADCAST:
                await self._fanout_broadcast(env)
            case EnvelopeKind.SEND | EnvelopeKind.ACK:
                await self._route_send_forwarded(env)
            case _:
                # Newer peers may send envelope kinds this host does not support.
                _log.warning(
                    "client %s sent envelope of unsupported kind %s",
                    sender.client_id,
                    env.kind.value,
                )

    async def _route_app(self, sender: ConnectedClient, env: Envelope) -> None:
        """Take or pass on an APP message that the table of rights allows.

        A reply needs no right: it counts only from the node that was asked.
        """
        try:
            msg = parse_app_envelope(env)
        except AppMessageError as exc:
            _log.warning(
                "client %s sent malformed APP: %s",
                sender.client_id,
                exc,
            )
            return
        if msg.in_reply_to is not None:
            if self._waits_for(msg.in_reply_to, env.to_node):
                self._take_reply(sender, msg)
            else:
                await self._forward_reply(sender, env)
            return
        ask = Ask(
            target=env.to_node,
            namespace=msg.namespace,
            type=msg.type,
            body=msg.body,
            open_requests=self.open_requests(sender.client_id),
        )
        # Refused before the target is looked up: the answer tells nothing of it.
        is_own = sender.client_id == HOST_NODE_ID
        if not is_own and not self.rights.permits(ask):
            _log.warning(
                "refused a request of a client",
                client_name=sender.client_id,
                target=env.to_node,
                namespace=msg.namespace,
                msg_type=msg.type,
            )
            if msg.request_id is not None:
                await self._answer_unserved(sender, msg.request_id, "not_allowed")
        elif env.to_node == HOST_NODE_ID and (
            is_own or self._is_served_here(HOST_NODE_ID, msg.namespace)
        ):
            self._serve_app(sender, msg)
        else:
            again = (msg.namespace, msg.type) in SENT_AGAIN
            await self._forward_request(sender, env, again)

    async def _forward_request(
        self, sender: ConnectedClient, env: Envelope, sent_again: bool
    ) -> None:
        """Pass a message on, and answer a request that cannot be passed on.

        One that is ``sent_again`` counts a silent client as not connected.
        """
        target = self._clients.get(env.to_node)
        silent = sent_again and self.patience_with(env.to_node) <= 0
        if target is None or silent:
            if env.request_id is not None:
                await self._answer_unserved(sender, env.request_id, "not_connected")
            return
        if env.request_id is not None:
            sender.forwarded[env.request_id] = target.client_id
            if len(sender.forwarded) > MAX_FORWARDED_REQUESTS:
                sender.forwarded.pop(next(iter(sender.forwarded)))
            if sent_again:
                target.sent_again[env.request_id] = sender
                if target.silence_task is None:
                    target.silence_task = asyncio.create_task(
                        self._tell_silence(target)
                    )
        try:
            await self._enqueue(target, env)
        except BackpressureError:
            pass

    async def _tell_silence(self, target: ConnectedClient) -> None:
        """Answer the requests to ``target`` that are sent again once it is silent."""
        try:
            while not target.is_disconnecting:
                target.sent_again = {
                    request_id: asker
                    for request_id, asker in target.sent_again.items()
                    if request_id in asker.forwarded and not asker.is_disconnecting
                }
                if not target.sent_again:
                    break
                left = self.patience_with(target.client_id)
                if left > 0:
                    await asyncio.sleep(left)
                    continue
                request_id, asker = target.sent_again.popitem()
                if asker.forwarded.pop(request_id, None) is not None:
                    await self._answer_unserved(asker, request_id, "not_connected")
        finally:
            target.silence_task = None

    async def _forward_reply(self, sender: ConnectedClient, env: Envelope) -> None:
        """Pass a reply on to the client whose request was passed on to ``sender``."""
        asker = self._clients.get(env.to_node)
        if asker is None or asker.forwarded.get(env.in_reply_to) != sender.client_id:
            _log.debug(
                "dropping a reply nobody waits for",
                client_name=sender.client_id,
                target=env.to_node,
            )
            return
        del asker.forwarded[env.in_reply_to]
        sender.sent_again.pop(env.in_reply_to, None)
        try:
            await self._enqueue(asker, env)
        except BackpressureError:
            pass

    async def _answer_unserved(
        self, asker: ConnectedClient, request_id: str, kind: str
    ) -> None:
        """Tell a client why its request to another client gets no result."""
        answer = build_app_envelope(
            from_node=HOST_NODE_ID,
            to_node=asker.client_id,
            namespace="lab",
            type="unserved",
            body=error_body(kind, f"request not served: {kind}"),
            in_reply_to=request_id,
        )
        try:
            await self._enqueue(asker, answer)
        except BackpressureError:
            pass

    async def _route_send_forwarded(self, env: Envelope) -> None:
        """Route a forwarded envelope without disconnecting its sender on backpressure."""
        try:
            await self._route_send(env)
        except BackpressureError:
            pass

    async def _route_send(self, env: Envelope) -> None:
        client = self._resolve_client(env)
        if client is not None:
            await self._enqueue(client, env)

    def _resolve_client(self, env: Envelope) -> ConnectedClient | None:
        """The client an envelope is for: by node name, creature ref, then channel."""
        if (named := self._clients.get(env.to_node)) is not None:
            return named
        target_node: str | None = self._addressing.resolve_creature(env.to_node)
        if target_node is None and env.to_node.startswith("channel://"):
            channel = env.to_node[len("channel://") :]
            target_node = self._addressing.pick_listener(channel)
        if target_node is None:
            target_node = env.to_node
        if target_node == HOST_NODE_ID:
            # The host does not own a local SEND endpoint.
            return None
        client = self._clients.get(target_node)
        if client is None:
            _log.debug(
                "dropping SEND to unknown node %s (seq=%d)",
                env.to_node,
                env.seq,
            )
        return client

    async def _fanout_broadcast(self, env: Envelope) -> None:
        channel = env.to_node
        if channel.startswith("topic://"):
            channel = channel[len("topic://") :]
        # Broadcast is fire-and-forget, so one full outbox cannot block other listeners.
        for node_id in self._addressing.listeners(channel):
            client = self._clients.get(node_id)
            if client is None:
                continue
            try:
                await self._enqueue(client, env)
            except BackpressureError:
                pass

    async def _handle_control(
        self,
        sender: ConnectedClient,
        env: Envelope,
    ) -> None:
        try:
            control_type, fields = parse_control(env)
        except ControlError as exc:
            _log.warning(
                "client %s sent malformed CONTROL: %s",
                sender.client_id,
                exc,
            )
            return
        match control_type:
            case "subscribe":
                channel = fields.get("channel")
                if isinstance(channel, str):
                    self._addressing.register_listener(channel, sender.client_id)
            case "unsubscribe":
                channel = fields.get("channel")
                if isinstance(channel, str):
                    self._addressing.unregister_listener(channel, sender.client_id)
            case "register_creature":
                ref = fields.get("ref")
                if isinstance(ref, str):
                    owner = self._addressing.resolve_creature(ref)
                    if owner not in (None, sender.client_id):
                        _log.warning(
                            "refused a creature ref another client registered",
                            client_name=sender.client_id,
                            ref=ref,
                            owner=owner,
                        )
                        return
                    self._addressing.register_creature(ref, sender.client_id)
            case "unregister_creature":
                ref = fields.get("ref")
                if isinstance(ref, str) and (
                    self._addressing.resolve_creature(ref) == sender.client_id
                ):
                    self._addressing.unregister_creature(ref)
            case _:
                handler = self._control_handlers.get(control_type)
                if handler is None:
                    _log.debug(
                        "client %s sent CONTROL %r (no handler registered)",
                        sender.client_id,
                        control_type,
                    )
                    return
                try:
                    await handler(sender, env, fields)
                except Exception:
                    _log.exception(
                        "registered CONTROL handler for %r raised",
                        control_type,
                    )

    def _waits_for(self, request_id: str, to_node: str) -> bool:
        """Whether a reply is for this process, not for a node that asked through it."""
        if to_node != HOST_NODE_ID:
            return False
        own = self._clients.get(HOST_NODE_ID)
        return own is None or request_id not in own.forwarded

    def _take_reply(self, sender: ConnectedClient, msg: AppMessage) -> None:
        """Complete the request of the host that ``sender`` was asked."""
        future = self._pending_requests.get(msg.in_reply_to)
        asked = self._pending_request_targets.get(msg.in_reply_to)
        if future is None or future.done() or asked != sender.client_id:
            _log.debug(
                "dropping a reply the host does not wait for",
                client_name=sender.client_id,
                in_reply_to=msg.in_reply_to,
            )
            return
        _log.debug(
            "APP response received",
            from_node=sender.client_id,
            namespace=msg.namespace,
            msg_type=msg.type,
            in_reply_to=msg.in_reply_to,
        )
        future.set_result(msg.body)

    def _serve_app(self, sender: ConnectedClient, msg: AppMessage) -> None:
        """Run the host's extension for a message and send its answer."""
        _log.debug(
            "APP request received",
            from_node=sender.client_id,
            namespace=msg.namespace,
            msg_type=msg.type,
            request_id=msg.request_id,
        )
        handler = self._app_extensions.get(msg.namespace)
        if handler is None:
            _log.debug(
                "client %s sent APP for namespace %r (no extension registered)",
                sender.client_id,
                msg.namespace,
            )
            if msg.request_id is None:
                return
            handler = answer_not_available
        # Run handlers separately so nested requests can receive responses on this read loop.
        asyncio.create_task(
            self._run_handler_and_reply(msg, handler),
            name=f"app_handler_{msg.namespace}_{msg.type}",
        )

    async def _run_handler_and_reply(
        self,
        msg: Any,
        handler: Any,
    ) -> None:
        """Run an APP extension and reply with its result, or that it failed."""
        try:
            result = await handler(msg)
            if msg.request_id is None or result is None:
                return
            response = build_reply(msg, from_node=HOST_NODE_ID, body=result)
        except Exception:
            _log.exception(
                "APP extension for %r raised handling %r",
                msg.namespace,
                msg.type,
            )
            if msg.request_id is None:
                return
            response = build_reply(
                msg, from_node=HOST_NODE_ID, body=handler_failed(msg)
            )
        _log.debug(
            "APP response sent",
            to_node=msg.sender_node,
            namespace=msg.namespace,
            msg_type=msg.type,
            in_reply_to=msg.request_id,
        )
        # A full sender outbox must not fail the background handler task.
        await self._route_send_forwarded(response)

    async def _enqueue(self, client: ConnectedClient, env: Envelope) -> None:
        """Enqueue without waiting, raising when the client outbox is full."""
        try:
            await client.send_buffer.put(env, wait=False)
        except BackpressureError:
            _log.error(
                "backpressure: dropping envelope to client %s " "(overflow_count=%d)",
                client.client_id,
                client.send_buffer.overflow_count,
            )
            raise

    async def _reaper_loop(self) -> None:
        try:
            while not self._stopped:
                await asyncio.sleep(self._reaper_interval_seconds)
                for node_id in self._clients:
                    self._note_heard(node_id)
                lost = self._membership.check_lost(now=awake())
                for node_id in lost:
                    _log.warning(
                        "membership lost (heartbeat timeout)",
                        client_name=node_id,
                    )
                    client = self._clients.get(node_id)
                    if client is not None:
                        await self._disconnect_client(
                            client, reason="heartbeat timeout"
                        )
        except asyncio.CancelledError:
            pass


_BUILTIN_CONTROL_TYPES = frozenset(
    {"subscribe", "unsubscribe", "register_creature", "unregister_creature"}
)


__all__ = ["ConnectedClient", "ControlHandler", "HostEngine"]
