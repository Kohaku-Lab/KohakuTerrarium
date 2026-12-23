"""Reads of what runs on a machine from which nothing comes any more."""

import os
import time

import pytest
from fastapi import HTTPException

from kohakuterrarium.api.routes.sessions_v2.creatures.chat import creature_history
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory._internal.app.heard import NodeSilentError
from kohakuterrarium.laboratory.adapters._worker_session import WorkerSessionAttacher
from kohakuterrarium.laboratory.adapters.terrarium.runtime import (
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from tests.helpers.lab_sockets import Heard, Wire, join, laboratory

pytestmark = pytest.mark.timeout(60)


async def test_reads_of_a_silent_machine_end_soon_and_name_it(tmp_path):
    async with laboratory("w2", beat=0.5) as (host, w2), Wire(host) as wire:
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
            assert time.monotonic() - began < 3
            return page

        try:
            a = await service.add_creature(AgentConfig(name="alice"), on_node="w1")
            b = await service.add_creature(AgentConfig(name="bob"), on_node="w2")
            assert (await history(a, "alice")).status_code == 200

            wire.go_dead()
            for name in ("alice", a.creature_id, "alice"):
                with pytest.raises(HTTPException) as failure:
                    await history(a, name)
                assert failure.value.status_code == 504
                assert failure.value.detail == "machine 'w1' does not answer"
            with pytest.raises(NodeSilentError, match="machine 'w1' does not answer"):
                await service.chat_history(a.creature_id)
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
