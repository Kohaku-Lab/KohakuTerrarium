"""Unit tests for :mod:`kohakuterrarium.studio.sessions.owner`."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session.store.owners import owners_of
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.handles import Session
from kohakuterrarium.studio.sessions.owner import record_owner
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService


async def test_a_local_session_names_who_started_it(tmp_path):
    async with Terrarium(session_dir=str(tmp_path)) as engine:
        service = LocalTerrariumService(engine)
        session = await lifecycle.start_creature(
            service, config=AgentConfig(name="alpha")
        )
        meta = engine._session_stores[session.session_id].meta
        await record_owner(service, session, "")
        assert owners_of(meta) == []
        await record_owner(service, session, "7")
        assert owners_of(meta) == ["7"]


@pytest.mark.parametrize("answer", [{"ok": True}, {"error": {"kind": "unknown_type"}}])
async def test_a_worker_is_told_and_may_refuse(answer, caplog):
    asked = []

    async def request(**message):
        asked.append(message)
        return answer

    service = SimpleNamespace(
        connected_nodes=lambda: ["w1"], _host=SimpleNamespace(request=request)
    )
    session = Session(session_id="s", name="n", home_node="w1")
    with caplog.at_level("WARNING", "kohakuterrarium"):
        await record_owner(service, session, "7")
    [message] = asked
    assert (message["to_node"], message["type"]) == ("w1", "add_owner")
    assert message["body"] == {"session_id": "s", "owner": "7"}
    assert ("owner not saved" in caplog.text) is ("error" in answer)
