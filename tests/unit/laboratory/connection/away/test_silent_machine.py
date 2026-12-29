"""Reads of what runs on a machine from which nothing comes any more."""

import asyncio
import os
import socket
import time
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from kohakuterrarium.api.routes.sessions_v2.creatures.chat import creature_history
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory._internal import host as host_module
from kohakuterrarium.laboratory._internal.app.heard import NodeSilentError
from kohakuterrarium.laboratory._internal.transport import ws
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.machines.answers._worker_session import WorkerSessionAttacher
from kohakuterrarium.machines.answers.terrarium.runtime import (
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.utils.timing.clock import AwakeTime, elapsed
from tests.helpers.machines.lab_sockets import Heard, Wire, join, laboratory

pytestmark = pytest.mark.timeout(60)


async def test_reads_of_a_silent_machine_end_soon_and_name_it(tmp_path):
    async with laboratory("w2", beat=2.0) as (host, w2), Wire(host) as wire:
        w1 = await join(host, "w1", over=wire)
        service = MultiNodeTerrariumService(host=host)
        engines, attachers = {}, []
        for node in (w1, w2):
            engine = engines[node.client_id] = Terrarium()
            sessions = WorkerSessionAttacher(
                engine, node, session_dir=tmp_path / node.client_id
            )
            attachers.append(sessions)
            TerrariumRuntimeAdapter(engine, node, session_attacher=sessions)
            service.add_remote(node.client_id)

        async def history(info, name):
            began = time.monotonic()
            page = await creature_history(info.graph_id, name, service=service)
            # A silence is three seconds long here; the answer to a request 30.
            assert time.monotonic() - began < 15
            return page

        try:
            a = await service.add_creature(AgentConfig(name="alice"), on_node="w1")
            b = await service.add_creature(AgentConfig(name="bob"), on_node="w2")
            assert (await history(a, "alice")).status_code == 200

            wire.go_dead()
            with pytest.raises(NodeSilentError, match="machine 'w1' does not answer"):
                await service.chat_history(a.creature_id)
            for name in ("alice", a.creature_id, "alice"):
                with pytest.raises(HTTPException) as failure:
                    await history(a, name)
                assert failure.value.status_code == 504
                assert failure.value.detail == "machine 'w1' does not answer"
            assert (await history(b, "bob")).status_code == 200
            with pytest.raises(HTTPException) as failure:
                await history(b, "alice")
            assert failure.value.detail == "creature 'alice' not found"

            service.drop_remote("w1")
            with pytest.raises(HTTPException) as failure:
                await history(a, "alice")
            assert failure.value.status_code == 404
            assert failure.value.detail == "machine 'w1' is not connected"
        finally:
            for sessions in attachers:
                sessions.close_all()
            await w1.stop()
            for engine in engines.values():
                await engine.shutdown()


async def test_a_closing_end_waits_for_what_has_not_left_yet(monkeypatch):
    """The short wait for the goodbye of a silent machine is not for a slow line."""
    monkeypatch.setattr(ws, "GOODBYE_SECONDS", 0.05)
    monkeypatch.setattr(ws, "UNSENT_SECONDS", 40)
    transport, message = WebSocketTransport(), os.urandom(2_000_000)
    server = await transport.serve("127.0.0.1:0")
    async with Wire(SimpleNamespace(_server=server)) as wire:
        wire.pace = (400_000, 0.02)
        sender = await transport.connect(wire.address)
        receiver = await anext(server.connections())
        receiver.trust()
        # Else the system takes the whole message over at once.
        line = sender._ws.transport.get_extra_info("socket")
        line.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 16_384)
        sending = asyncio.create_task(sender.send_frame(message))
        await asyncio.sleep(0.05)
        closing = asyncio.create_task(sender.close())
        assert await receiver.recv_frame() == message
        await asyncio.gather(closing, sending)
        await server.close()


async def test_a_slow_answer_is_waited_for_while_the_machine_is_heard():
    async with laboratory(beat=0.5) as (host,), Wire(host) as wire:
        wire.pace = (1_000, 0.1)
        w1 = await join(host, "w1", over=wire)
        service = MultiNodeTerrariumService(host=host)
        service.add_remote("w1")
        text = os.urandom(20_000).hex()
        heard = Heard(w1, "terrarium.runtime", {"history": [{"text": text}]})
        try:
            # One frame that takes longer than a silent machine is waited for.
            began = time.monotonic()
            assert await service.service_for("w1").chat_history("c") == [{"text": text}]
            assert time.monotonic() - began > 1.5
            assert heard.messages[0].type == "chat_history"
        finally:
            await w1.stop()


async def test_nobody_is_lost_over_a_sleep(monkeypatch):
    """Both ends wake at the same moment; neither was silent for that long."""
    slept, lost = [0.0], []
    awake = AwakeTime(lambda: elapsed() + slept[0])
    for module in (ws, host_module):
        monkeypatch.setattr(module, "awake", awake)
    async with laboratory("w1") as (host, w1):
        host.on_node_disconnect(lost.append)
        slept[0] = 8 * 3600.0
        for _ in range(6):
            assert host.patience_with("w1") > 0
            await asyncio.sleep(0.1)
        assert host.alive_clients() == {"w1"} and lost == []
        assert w1.is_connected
