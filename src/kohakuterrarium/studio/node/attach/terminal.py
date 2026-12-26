"""The ``attach.terminal`` stream: a shell in the working folder of a creature."""

import json
from collections import Counter
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.studio.node.attach.pty.router import pty_session, session_cwd
from kohakuterrarium.terrarium.service.node.registry import node_stream
from kohakuterrarium.terrarium.service.node.stream import NodePort
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.limits import current_limits

# By the engine of the creatures: how many shells are open for each creature.
_open: WeakKeyDictionary[Any, Counter[str]] = WeakKeyDictionary()


def open_terminals(engine: Any) -> list[str]:
    """The name of the creature of each open terminal, also of one where nothing runs."""
    return [creature.name for creature in _with_terminals(engine)]


def _with_terminals(engine: Any) -> list[Any]:
    by_id = {one.creature_id: one for one in engine.list_creatures()}
    ids = _open.get(engine, Counter()).elements()
    return [by_id[one] for one in ids if one in by_id]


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
    cwd = session_cwd(service.engine.get_creature(creature_id))
    port.ready({"cwd": cwd})
    counted = _open.setdefault(service.engine, Counter())
    counted[creature_id] += 1
    try:
        await pty_session(_PortSocket(port), cwd)
    finally:
        counted[creature_id] -= 1


__all__ = ["attach_terminal", "open_terminals"]
