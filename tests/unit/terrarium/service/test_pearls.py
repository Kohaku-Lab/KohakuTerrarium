"""Unit tests for :mod:`kohakuterrarium.terrarium.service.pearls`."""

import pytest

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.unit.terrarium.multi_node.test_service import _info
from tests.unit.terrarium.multi_node.test_service import _make_service as _make_cluster
from tests.unit.terrarium.service.test_remote import _make_service

CALLS = [
    ("list_pearls", {"branch_view": {1: 2}}),
    ("read_pearl_version", {"pearl_id": "p", "version_id": "v"}),
    ("read_pearl_content", {"pearl_id": "p", "version_id": "v"}),
    ("restore_pearl", {"pearl_id": "p", "version_id": "v"}),
    ("save_pearl", {"pearl_id": "p", "based_on": "v", "content": "x", "title": None}),
    ("report_page_errors", {"pearl_id": "p", "version_id": "v", "errors": []}),
    ("make_pearl", {"kind": "doc", "title": "T", "content": "x", "artifact": None}),
]


@pytest.mark.parametrize(("verb", "kwargs"), CALLS)
async def test_remote_sends_one_request_and_raises_the_workers_error(verb, kwargs):
    sent_back, answer = {"answer": verb}, {"answer": verb}
    if verb == "read_pearl_content":
        sent_back = {"content_b64": "iQE=", "media_type": "image/png"}
        answer = {"content": b"\x89\x01", "media_type": "image/png"}
    service = _make_service({verb: sent_back})
    assert await getattr(service, verb)("c1", **kwargs) == answer
    ((_, sent, body),) = service._sender.calls
    assert sent == verb and body == {"creature_id": "c1", **kwargs}

    failing = _make_service({verb: {"error": {"kind": "not_found", "message": "gone"}}})
    with pytest.raises(Exception, match="gone"):
        await getattr(failing, verb)("c1", **kwargs)


@pytest.mark.parametrize(("verb", "kwargs"), CALLS)
async def test_multi_node_asks_the_node_that_runs_the_creature(verb, kwargs):
    asked = []

    async def answer(creature_id, **given):
        asked.append((creature_id, given))
        return {"answer": verb}

    service = _make_cluster({"w1": [_info("c1")], "w2": [_info("c2")]})
    setattr(service._remotes["w1"], verb, answer)
    assert await getattr(service, verb)("c1", **kwargs) == {"answer": verb}
    assert asked == [("c1", kwargs)]


async def test_local_without_a_session_lists_nothing_and_finds_nothing():
    engine = await TestTerrariumBuilder().with_creature("alice").build()
    try:
        service = LocalTerrariumService(engine)
        assert await service.list_pearls("alice") == {"recorded": False, "pearls": []}
        with pytest.raises(NotFoundError):
            await service.read_pearl_version("alice", pearl_id="p", version_id="v")
        for verb in ("save_pearl", "report_page_errors", "make_pearl"):
            with pytest.raises(NotFoundError):
                await getattr(service, verb)("alice", **dict(CALLS)[verb])
    finally:
        await engine.shutdown()
