"""Unit tests for :mod:`kohakuterrarium.studio.sessions.owner`."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.studio.sessions.handles import Session
from kohakuterrarium.studio.sessions.owner import record_owner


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
