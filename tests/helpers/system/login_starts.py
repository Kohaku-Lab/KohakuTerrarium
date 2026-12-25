"""The start at login of either system, wherever a test runs, and a host to join."""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from kohakuterrarium.api.node import make_node
from kohakuterrarium.cli.worker import service
from kohakuterrarium.hosting.at_login import entries
from kohakuterrarium.hosting.at_login import here
from kohakuterrarium.hosting.at_login import worker
from kohakuterrarium.laboratory._internal.door import Door
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from tests.helpers.machines.lab_sockets import address_of

SYSTEMS = {"win32": entries.RunKey, "darwin": entries.LaunchAgents}
if os.name == "posix":
    # systemd wants a link, which a user of Windows may not make.
    SYSTEMS["linux"] = entries.UserUnits


def use_system(monkeypatch, name: str):
    """Keep entries as ``name`` does; returns them."""
    for module in (service, worker):
        monkeypatch.setattr(module, "login_entries", SYSTEMS[name])
    if name == "linux":
        monkeypatch.setattr(service, "_is_supported_platform", lambda: True)
    # The folder of a test has a long path.
    monkeypatch.setattr(entries, "LONGEST_COMMAND", 2000)
    monkeypatch.setattr(here, "_worker", None)
    return SYSTEMS[name]()


@asynccontextmanager
async def open_host(folder: Path):
    """A host that lets every worker in: its address, its service and the shown tokens."""
    tokens = []

    async def let_in(token):
        tokens.append(token)
        return host

    node = make_node(folder)
    host = await node.open()
    door = Door(WebSocketTransport(), let_in)
    await door.open("127.0.0.1", 0)
    try:
        yield address_of(door), node.service, tokens
    finally:
        await door.close()
        await node.stop()
