"""What a machine asks and tells its host about the mirror of a session."""

import asyncio
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.laboratory.protocols import LabNotifier, LabSender
from kohakuterrarium.session.json_safe import json_safe
from kohakuterrarium.session.mirror.channel_sync import ASK_KEY, CHANNEL_TYPE
from kohakuterrarium.session.own.copies import known_to_tell
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY
from kohakuterrarium.session.store.lifecycle.open import finish_owned
from kohakuterrarium.session.sync.wire import NAMESPACE
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How long the controller has to say what its mirror holds.
_ANSWER_SECONDS = 30.0


async def withdraw_session(
    node: LabNotifier,
    session_id: str,
    names: Collection[str],
    *,
    target_node: str = "_host",
) -> None:
    """Ask for the mirror of a deleted session to be deleted too.

    ``names`` are the only namespaces the session recorded.
    """
    try:
        await node.notify(
            to_node=target_node,
            namespace=NAMESPACE,
            type="withdraw",
            body={"session_id": session_id, "names": sorted(names)},
        )
    except Exception:  # pragma: no cover - depends on link
        logger.warning("session-sync: could not withdraw %r", session_id, exc_info=True)


async def mirror_ends(
    node: LabSender, session_id: str, *, target_node: str = "_host"
) -> dict[str, list[Any]] | None:
    """What this node's mirror of a session holds, once all sent before arrived.

    Per namespace, how many events, and the id and time of the last. None when the
    controller has no such mirror from this node. Raises when it does not answer.
    """
    answer = await _ask_mirror(node, "ends", session_id, target_node)
    return answer.get("ends")


async def _ask_mirror(
    node: LabSender,
    kind: str,
    session_id: str,
    target_node: str = "_host",
    **more: Any,
) -> dict[str, Any]:
    return await node.request(
        to_node=target_node,
        namespace=NAMESPACE,
        type=kind,
        body={"session_id": session_id, **more},
        timeout=_ANSWER_SECONDS,
    )


async def held_channels(
    node: LabSender, session_id: str, target_node: str = "_host"
) -> tuple[dict[str, list[Any]] | None, dict[str, list[Any]] | None]:
    """What this node's mirror of a session has of its events and of its channels.

    Per channel, how many messages, and the id and time of the last. None for the
    channels when the controller takes no channel messages.
    """
    how = {ASK_KEY: True}
    answer = await _ask_mirror(node, "ends", session_id, target_node, **how)
    return answer.get("ends"), answer.get(ASK_KEY)


async def send_channel_message(
    node: LabNotifier, session_id: str, channel: str, seq: int, message: Mapping
) -> None:
    """Send the mirror one channel message under the number it has there."""
    told = {"channel": channel, "seq": seq, "data": json_safe(dict(message))}
    body = {"session_id": session_id, **told}
    await node.notify(
        to_node="_host", namespace=NAMESPACE, type=CHANNEL_TYPE, body=body
    )


async def wanted_part(node: LabSender, session_id: str) -> dict[str, Any] | None:
    """What the controller wants of a session that it or another machine has now.

    None when this node has the session still, or never had it. Raises when that is
    not settled yet or the controller does not answer.
    """
    answer = await _ask_mirror(node, "ends", session_id)
    if answer.get("unsettled"):
        raise RuntimeError(f"the session {session_id!r} is being resumed elsewhere")
    return answer.get("part")


async def part_sent(node: LabSender, part_id: str) -> None:
    """Tell the controller that a part is complete; returns once that is saved there."""
    answer = await _ask_mirror(node, "part_done", part_id)
    if not answer.get("ok"):
        raise RuntimeError(f"the controller did not take the part {part_id!r}")


async def announce_copy(
    node: LabNotifier,
    path: str | Path,
    *,
    session_id: str,
    changes: Mapping[str, Any],
) -> None:
    """Start a mirror ``session_id`` of the session file at ``path``.

    It gets the metadata of the file with ``changes``; :func:`~.complete.complete_mirror`
    sends the events.
    """
    meta = await finish_owned(asyncio.to_thread(read_session_meta, path))
    meta.pop(SUCCESSOR_KEY, None)
    meta |= known_to_tell(meta, path) | dict(changes)
    body = {"session_id": session_id, "meta": json_safe(meta)}
    await node.notify(to_node="_host", namespace=NAMESPACE, type="meta", body=body)


__all__ = [
    "announce_copy",
    "held_channels",
    "mirror_ends",
    "part_sent",
    "send_channel_message",
    "wanted_part",
    "withdraw_session",
]
