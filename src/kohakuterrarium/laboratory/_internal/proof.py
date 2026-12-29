"""How a paired machine and its host prove to each other who they are.

After the Hello the host signs the random numbers of both ends and its address with its
key. The machine answers with a signature of its own once that one is right and names the
address the machine went to: whoever stands between two addresses gets none. No key crosses
the line.
"""

import secrets
from collections.abc import Callable
from typing import Any

from kohakuterrarium.laboratory._internal.control import (
    ControlError,
    build_control,
    parse_control,
)
from kohakuterrarium.laboratory._internal.envelope import Envelope, EnvelopeDecodeError
from kohakuterrarium.laboratory._internal.protocol import (
    HOST_NODE_ID,
    LAB_PROTOCOL_VERSION,
    HelloPayload,
    OtherHostError,
    build_hello,
)
from kohakuterrarium.laboratory._internal.transport.base import Connection, Transport
from kohakuterrarium.laboratory.pairing.address import line_of
from kohakuterrarium.laboratory.pairing.joined import Joined
from kohakuterrarium.laboratory.pairing.keys import HOST, MACHINE, is_signed, sign

_FROM_HOST = "prove"
_FROM_MACHINE = "proof"
_FEWEST_SIGNS = 16


def new_nonce() -> str:
    """A random number that is used for one connection."""
    return secrets.token_urlsafe(24)


async def ask_proof(
    conn: Connection, hello: HelloPayload, host_key: str, address: str
) -> Callable[[str], bool]:
    """Prove the host at ``address`` to a machine and take its answer.

    Returns whether that answer was made with the key of a given public half. Raises
    :class:`ControlError` or ``EnvelopeDecodeError`` for another message.
    """
    if len(hello.nonce) < _FEWEST_SIGNS:
        raise ControlError("the machine sent no random number")
    nonce = new_nonce()
    said = hello.pairing, hello.nonce, nonce, address
    proof = {"nonce": nonce, "signature": sign(host_key, HOST, *said)}
    await _send(conn, HOST_NODE_ID, hello.client_name, _FROM_HOST, proof)
    answer = _read(Envelope.decode(await conn.recv_frame()), _FROM_MACHINE)
    signature = _word(answer, "signature")
    return lambda public: is_signed(public, signature, MACHINE, *said)


async def answer_proof(
    conn: Connection, first: Envelope, joined: Joined, nonce: str, name: str
) -> None:
    """Check the ``first`` answer to a Hello with ``nonce``, then prove this machine.

    Raises :class:`OtherHostError` and sends nothing when it is not the known host, or
    that host at another address.
    """
    said = checked_host(first, joined, nonce)
    proof = {"signature": sign(joined.key, MACHINE, *said)}
    await _send(conn, name, HOST_NODE_ID, _FROM_MACHINE, proof)


def checked_host(first: Envelope, joined: Joined, nonce: str) -> tuple[str, ...]:
    """What both ends said, when the known host signed it; else :class:`OtherHostError`."""
    try:
        proof = _read(first, _FROM_HOST)
        said = joined.id, nonce, _word(proof, "nonce"), joined.address
        if is_signed(joined.host_key, _word(proof, "signature"), HOST, *said):
            return said
    except ControlError:
        pass
    raise OtherHostError(
        f"another KohakuTerrarium answers at {joined.address}, or one that is too old"
    )


async def is_at(transport: Transport, joined: Joined, name: str) -> bool:
    """Whether the host of a pairing answers at its address. Nothing is proven to it.

    Raises :class:`ConnectionRefused` or :class:`ConnectionClosed` when nobody does.
    """
    conn = await transport.connect(line_of(joined.address))
    nonce = new_nonce()
    hello = HelloPayload(
        protocol_version=LAB_PROTOCOL_VERSION,
        framework_version="",
        client_name=name,
        token="",
        pairing=joined.id,
        nonce=nonce,
    )
    try:
        await conn.send_frame(build_hello(hello).encode())
        checked_host(Envelope.decode(await conn.recv_frame()), joined, nonce)
    except (OtherHostError, EnvelopeDecodeError):
        return False
    finally:
        await conn.close()
    return True


async def _send(
    conn: Connection, sender: str, to: str, what: str, fields: dict[str, Any]
) -> None:
    body = {"control": what, **fields}
    env = build_control(from_node=sender, to_node=to, stream_id=0, seq=0, body=body)
    await conn.send_frame(env.encode())


def _read(env: Envelope, expected: str) -> dict[str, Any]:
    what, fields = parse_control(env)
    if what != expected:
        raise ControlError(f"expected {expected!r}, got {what!r}")
    return fields


def _word(fields: dict[str, Any], name: str) -> str:
    value = fields.get(name)
    if not isinstance(value, str):
        raise ControlError(f"{name!r} is missing")
    return value


__all__ = [
    "answer_proof",
    "ask_proof",
    "checked_host",
    "is_at",
    "new_nonce",
]
