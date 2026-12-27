"""Unit tests for :mod:`kohakuterrarium.terrarium.service.guests`."""

import pytest

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.machines.answers.terrarium import runtime as adapter_mod
from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.limited import acting_as
from kohakuterrarium.terrarium.service.open_folders import OpenFolders
from kohakuterrarium.terrarium.service.remote import RemoteTerrariumService
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.terrarium.service.wire import (
    pack_graph_topology,
    unpack_graph_topology,
)
from kohakuterrarium.utils.file.scope import FolderScope
from kohakuterrarium.utils.limits import Limits

from tests.unit.terrarium.guest.conftest import graph  # noqa: F401


async def test_a_worker_seats_and_serves_a_guest(graph):  # noqa: F811
    engine, ada, _bob = graph

    class Node:
        node_id = "w1"

        def register_app_extension(self, namespace, handler):
            self.handler = handler

        def unregister_app_extension(self, namespace):
            self.handler = None

    node = Node()
    adapter = adapter_mod.TerrariumRuntimeAdapter(engine, node)
    try:

        async def ask(message, **body):
            return await adapter._dispatch(
                AppMessage(
                    namespace=adapter.NAMESPACE,
                    type=message,
                    body=body,
                    sender_node="_host",
                    request_id="r",
                    in_reply_to=None,
                )
            )

        seat = await ask(
            "seat_guest", creature_id=ada.creature_id, guest_id="g", name="claude"
        )
        assert (seat["name"], seat["graph_id"]) == ("claude", ada.graph_id)
        here = await ask("guest_request", creature_id="g", verb="who", body={})
        assert [c["name"] for c in here["creatures"]] == ["ada", "bob"]
        lost = await ask("guest_request", creature_id="nobody", verb="who", body={})
        assert lost["error"]["kind"] == "creature_not_hosted"
    finally:
        adapter.detach()


async def test_local_tells_a_sent_away_guest_from_an_absent_one(graph):  # noqa: F811
    engine, ada, _bob = graph
    service = LocalTerrariumService(engine)
    seat = {"guest_id": "g", "name": "claude"}
    with pytest.raises(NotFoundError):
        await service.guest_request("g", verb="who", body={})
    await service.seat_guest(ada.creature_id, **seat)
    [topology] = await service.list_graphs()
    packed = unpack_graph_topology(pack_graph_topology(topology))
    assert packed.guests == {"g"} and "g" not in packed.resident_ids
    info = await service.get_creature_info("g")
    assert info.guest["waiting"] is False
    await service.remove_creature("g")
    assert await service.seat_guest(ada.creature_id, **seat) == {"dismissed": True}


async def test_a_privileged_guest_is_not_shown_as_the_root(graph):  # noqa: F811
    engine, ada, _bob = graph
    ada.is_privileged = False
    service = LocalTerrariumService(engine)
    await service.seat_guest(
        ada.creature_id, guest_id="g", name="claude", privileged=True
    )
    [shown] = (await service.runtime_graph_snapshot())["graphs"]
    assert [c["name"] for c in shown["creatures"] if c["is_root"]] == []
    assert [c["name"] for c in shown["creatures"] if c.get("guest")] == ["claude"]


async def test_a_limited_accounts_guest_is_limited_on_another_machine(
    graph, tmp_path  # noqa: F811
):
    engine, ada, _bob = graph
    open_dir, other = tmp_path / "open", tmp_path / "other"
    for folder in (open_dir, other):
        folder.mkdir()
        (folder / "config.yaml").write_text(
            "name: kid\nmodel: scripted\nsystem_prompt: x\n"
            "input: {type: none}\noutput: {type: none}\n"
            "tools: [{name: read}, {name: bash}]\n",
            encoding="utf-8",
        )

    class Node:
        node_id = "w1"

        def register_app_extension(self, namespace, handler):
            pass

        def unregister_app_extension(self, namespace):
            pass

    adapter = adapter_mod.TerrariumRuntimeAdapter(engine, Node())

    class Wire:
        async def request(self, *, to_node, namespace, type, body, timeout=None):
            message = AppMessage(
                namespace=namespace,
                type=type,
                body=body,
                sender_node="_host",
                request_id="r",
                in_reply_to=None,
            )
            return await adapter._dispatch(message)

    service = RemoteTerrariumService(sender=Wire(), target_node="w1", demux=None)
    folders = {"w1": OpenFolders(named=(str(open_dir),))}
    limited = CommandAuthority("user:7", False, folders)

    async def add(name, folder):
        """What the guest gets that adds a creature from ``folder``."""
        args = {"config_path": str(folder), "name": name, "pwd": str(folder)}
        answer = await service.guest_request(
            "g", verb="call", body={"tool": "group_add_node", "args": args}
        )
        made = [c for c in engine.list_creatures() if c.name == name]
        return answer, set(made[0].agent.registry.list_tools()) if made else None

    try:
        # It came while the account was trusted.
        await service.seat_guest(
            ada.creature_id, guest_id="g", name="claude", privileged=True
        )
        assert "bash" in (await add("free", other))[1]
        with acting_as(lambda: limited, Limits(FolderScope)):
            answer, tools = await add("inside", open_dir)
            assert tools is not None, answer
            assert "read" in tools and "bash" not in tools
            answer, tools = await add("outside", other)
            assert answer["failed"] and tools is None
    finally:
        adapter.detach()
