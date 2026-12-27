"""The ``attach.terminal`` stream: a shell in the working folder of a creature."""

import json
from collections import Counter
from typing import Any

from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.studio.node.at_place.streams import carry
from kohakuterrarium.studio.node.attach.pty.router import pty_session, session_cwd
from kohakuterrarium.studio.node.attach.running import terminals
from kohakuterrarium.terrarium.service.node.registry import node_stream
from kohakuterrarium.terrarium.service.node.stream import NodePort
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.limits import current_limits


class _PortSocket:
    """A port as the part of a websocket that ``pty_session`` uses."""

    def __init__(self, port: NodePort) -> None:
        self._port = port

    async def send_json(self, frame: dict[str, Any]) -> None:
        await self._port.send(frame)

    async def receive_text(self) -> str:
        return json.dumps(await self._port.receive())

    async def close(self) -> None:
        return None


@node_stream("attach.terminal")
async def attach_terminal(
    service: LocalTerrariumService, port: NodePort, *, creature_id: str
) -> None:
    """Run a shell for ``creature_id`` until it exits or the client leaves.

    A caller with limits gets none, as a shell reaches every folder.
    """
    if current_limits() is not None:
        raise PermissionError("Your account is limited and has no terminal.")
    creature = service.engine.get_creature(creature_id)
    hands = hands_of(creature.agent)
    cwd = session_cwd(creature) if hands is None else hands.folder
    port.ready({"cwd": cwd})
    counted = terminals.setdefault(service.engine, Counter())
    counted[creature_id] += 1
    try:
        if hands is None:
            await pty_session(_PortSocket(port), cwd)
        else:
            await carry(hands, port, "terminal", both_ways=True)
    finally:
        counted[creature_id] -= 1


__all__ = ["attach_terminal"]
