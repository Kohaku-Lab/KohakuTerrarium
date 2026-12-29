"""Asking a host in another network to let this computer join."""

import asyncio
from collections.abc import Collection
from dataclasses import dataclass, field
from typing import Any

import httpx

from kohakuterrarium.laboratory._internal.proof import end_pairing, is_at
from kohakuterrarium.laboratory._internal.transport.base import (
    ConnectionClosed,
    ConnectionRefused,
)
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.laboratory.pairing.address import START, WAIT, origin_of
from kohakuterrarium.laboratory.pairing.earlier import shown_of
from kohakuterrarium.laboratory.pairing.joined import Joined
from kohakuterrarium.laboratory.pairing.keys import is_public_key, new_key, public_of
from kohakuterrarium.machines.joined.errors import JoinError
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.outside.clients import async_client

logger = get_logger(__name__)

ANSWER_SECONDS = 30.0
# Somebody waits for the page or the command meanwhile.
LEAVE_SECONDS = 10.0
POLL_SECONDS = 1.0
# A tunnel that hiccups for a moment does not end the pairing.
_PATIENCE = 10
_LONGEST_NAME = 64


def address_in(typed: str) -> str:
    """The address somebody typed; raises :class:`JoinError` when it is none."""
    try:
        return origin_of(typed)
    except ValueError as exc:
        raise JoinError("address_wrong", typed) from exc


@dataclass(frozen=True)
class Asked:
    """A request that waits at the host: ``number`` is to be compared there."""

    address: str
    number: str
    host: str
    ticket: str = field(repr=False)
    key: str = field(repr=False)


async def ask(
    typed: str,
    code: str,
    name: str,
    before: Collection[Joined] = (),
    computers: Collection[str] = (),
    again: Collection[str] = (),
) -> Asked:
    """Bring the code to the host at an address.

    ``before`` are the pairings that this computer has or had, which a new one with the
    same host replaces, ``computers`` the ids of its workers and ``again`` those that the
    new one may go on as. Raises :class:`JoinError`.
    """
    address, key = address_in(typed), new_key()
    public = public_of(key)
    earlier = shown_of(code, public, before, computers, again)
    body = {"code": code, "name": name, "key": public, **earlier}
    try:
        async with async_client(timeout=ANSWER_SECONDS) as client:
            answer = await client.post(address + START, json=body)
    except httpx.HTTPError as exc:
        raise JoinError("not_reached", str(exc)) from exc
    said = _json(answer)
    if answer.status_code == 401 and said.get("error") == "code_not_valid":
        raise JoinError("code_not_valid")
    if not answer.is_success or not {"ticket", "number", "host"} <= said.keys():
        raise JoinError("no_machines_there", str(answer.status_code))
    host = "".join(sign for sign in str(said.get("host")) if sign.isprintable())
    return Asked(
        address, str(said["number"]), host[:_LONGEST_NAME], str(said["ticket"]), key
    )


async def answer_to(asked: Asked) -> tuple[Joined, str]:
    """Wait until somebody at the host decides; the pairing and the name of this machine.

    Raises :class:`JoinError` when it is refused or nobody answers in time.
    """
    failed = 0
    async with async_client(timeout=ANSWER_SECONDS) as client:
        while True:
            try:
                answer = await client.post(
                    asked.address + WAIT, json={"ticket": asked.ticket}
                )
                said, failed = _json(answer), 0
            except httpx.HTTPError as exc:
                said, failed = {"state": "waiting"}, failed + 1
                if failed > _PATIENCE:
                    raise JoinError("not_reached", str(exc)) from exc
            match said.get("state"):
                case "allowed":
                    return _pairing(asked, said)
                case "refused":
                    raise JoinError("refused")
                case "gone":
                    raise JoinError("no_answer")
            await asyncio.sleep(POLL_SECONDS)


def _pairing(asked: Asked, said: dict[str, Any]) -> tuple[Joined, str]:
    given = [str(said.get(part) or "") for part in ("id", "name", "host_key")]
    pairing, name, host_key = given
    if not pairing or not name or not is_public_key(host_key):
        raise JoinError("no_machines_there")
    return Joined(pairing, asked.address, asked.host, host_key, asked.key), name


async def check(joined: Joined, name: str) -> None:
    """Make sure that the host of ``joined`` is at its address.

    Raises :class:`JoinError` when another one answers, or nobody.
    """
    try:
        same = await asyncio.wait_for(
            is_at(WebSocketTransport(), joined, name), ANSWER_SECONDS
        )
    except (ConnectionRefused, ConnectionClosed, OSError, asyncio.TimeoutError) as exc:
        raise JoinError("not_reached", str(exc)) from exc
    if not same:
        raise JoinError("another_host")


async def tell_left(joined: Joined, name: str) -> bool:
    """Have the host of a pairing end it; False when that is still to do there."""
    try:
        end = end_pairing(WebSocketTransport(), joined, name)
        return await asyncio.wait_for(end, LEAVE_SECONDS)
    except (ConnectionRefused, ConnectionClosed, OSError, asyncio.TimeoutError) as exc:
        logger.info("the host was not told that this machine left", error=str(exc))
        return False


def _json(answer: httpx.Response) -> dict[str, Any]:
    try:
        said = answer.json()
    except ValueError:
        return {}
    return said if isinstance(said, dict) else {}


__all__ = ["Asked", "address_in", "answer_to", "ask", "check", "tell_left"]
