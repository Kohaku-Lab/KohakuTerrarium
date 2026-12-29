"""The first messages of a connection: read the Hello of a client, or refuse it."""

import platform

from kohakuterrarium.laboratory._internal.envelope import (
    Envelope,
    EnvelopeDecodeError,
    EnvelopeKind,
)
from kohakuterrarium.laboratory._internal.protocol import (
    LAB_PROTOCOL_VERSION,
    LEFT,
    BadNameError,
    HelloPayload,
    ProtocolError,
    RejectPayload,
    build_reject,
    parse_hello,
)
from kohakuterrarium.laboratory._internal.transport.base import (
    Connection,
    ConnectionClosed,
)
from kohakuterrarium.utils.logging import get_logger

_log = get_logger(__name__)


async def read_hello(conn: Connection) -> HelloPayload | None:
    """The Hello of a client, or None after closing a connection that sent none."""
    try:
        env = Envelope.decode(await conn.recv_frame())
        if env.kind is not EnvelopeKind.HELLO:
            _log.warning("first envelope is %s, not HELLO; closing", env.kind.value)
            await conn.close()
            return None
        hello = parse_hello(env)
    except ConnectionClosed:
        await conn.close()
        return None
    except EnvelopeDecodeError as exc:
        _log.warning("malformed first envelope: %s", exc)
        await conn.close()
        return None
    except BadNameError as exc:
        await _send_refusal(conn, "", "invalid_name", str(exc))
        return None
    except ProtocolError as exc:
        _log.warning("invalid Hello: %s", exc)
        await conn.close()
        return None

    _log.debug(
        "received HELLO",
        client_name=hello.client_name,
        protocol_version=hello.protocol_version,
        framework_version=hello.framework_version,
        capabilities=list(hello.capabilities),
    )
    return hello


async def refuse_newer(conn: Connection, hello: HelloPayload) -> None:
    """Refuse a client whose laboratory is newer than the one here."""
    _log.warning(
        "a worker is newer than this host: update KohakuTerrarium here with "
        "`kt self-update`, then start it again",
        client_name=hello.client_name,
        worker_laboratory=hello.protocol_version,
        host_laboratory=LAB_PROTOCOL_VERSION,
        worker_kt=hello.framework_version,
    )
    await refuse(
        conn,
        hello,
        reason="protocol_mismatch",
        detail=(
            f"laboratory version of the host {LAB_PROTOCOL_VERSION}, "
            f"of this machine {hello.protocol_version}"
        ),
    )


async def refuse(
    conn: Connection, hello: HelloPayload, *, reason: str, detail: str
) -> None:
    """Tell a client why it may not join, and close its connection."""
    await _send_refusal(conn, hello.client_name, reason, detail)


async def _send_refusal(conn: Connection, node: str, reason: str, detail: str) -> None:
    reject = build_reject(RejectPayload(reason=reason, detail=detail), to_node=node)
    try:
        await conn.send_frame(reject.encode())
    except ConnectionClosed:
        pass
    await conn.close()


async def tell_parted(conn: Connection, node: str, reason: str) -> None:
    """Tell a client that the user disconnected or removed it here, so that it stays off."""
    reject = RejectPayload(reason=reason, detail=platform.node())
    await conn.send_frame(build_reject(reject, to_node=node).encode())


async def refuse_disconnected(conn: Connection, hello: HelloPayload) -> None:
    """Refuse a client that the user disconnected here."""
    _log.debug("a disconnected client stays off", client_name=hello.client_name)
    await refuse(conn, hello, reason="disconnected", detail=platform.node())


async def refuse_removed(conn: Connection, hello: HelloPayload) -> None:
    """Refuse a machine whose pairing is not known here any more."""
    _log.warning("rejecting client: removed", client_name=hello.client_name)
    await refuse(conn, hello, reason="removed", detail=platform.node())


async def say_ended(conn: Connection, hello: HelloPayload) -> None:
    """Answer a machine that leaves: its pairing is good for nothing here."""
    _log.info("a machine left", client_name=hello.client_name)
    await refuse(conn, hello, reason=LEFT, detail=platform.node())


class NotYetError(Exception):
    """A client whose token will open a host here, once the server is set up."""


async def put_off(conn: Connection, hello: HelloPayload, why: NotYetError) -> None:
    """Tell a client to come back later."""
    _log.info("client has to wait", client_name=hello.client_name, why=str(why))
    await refuse(conn, hello, reason="not_yet", detail=str(why))


async def refuse_token(conn: Connection, hello: HelloPayload) -> None:
    """Refuse a client whose token opens nothing here."""
    _log.warning("rejecting client: auth failed", client_name=hello.client_name)
    await refuse(conn, hello, reason="auth_failed", detail="token validation failed")


__all__ = [
    "NotYetError",
    "put_off",
    "read_hello",
    "refuse",
    "refuse_disconnected",
    "refuse_newer",
    "refuse_removed",
    "say_ended",
    "refuse_token",
    "tell_parted",
]
