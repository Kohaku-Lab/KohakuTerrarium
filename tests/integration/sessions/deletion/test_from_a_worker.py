"""A conversation that ran on another machine is deleted, comes back, and goes for good.

A host and a worker over real WebSockets, driven through the routes of the server.
"""

import asyncio
from pathlib import Path

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.llm.media.stored import artifacts_folder
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.studio.persistence.deletion import waiting_copies
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.studio.sessions import lifecycle
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.waiting import wait_until

PICTURE = "generated_images/cat.png"


@pytest.fixture(autouse=True)
def _no_index_left():
    yield
    close_session_index()


GUEST = "guest_0123456789ab"


async def _session_with_picture(one) -> tuple[str, Path, Path]:
    """A running session of ``w1`` with a picture: its id, its file and its mirror."""
    started = await lifecycle.start_creature(
        one.service, config=AgentConfig(name="ann"), on_node="w1"
    )
    sid = started.session_id
    creature = one.engine.get_creature(started.creatures[0]["creature_id"])
    assert (await creature.run("hello", timeout=30)).ok
    store = creature.agent.session_store
    store.write_artifact(PICTURE, b"cat!")
    mirror = one.sessions / "mirror" / f"{sid}.kohakutr"
    await wait_until(lambda: _has_picture(mirror), what="the mirror")
    return sid, Path(store.path), mirror


async def _guest_asks(one, sid: str, mirror: Path) -> None:
    """An agent outside KT sits in the session and asks the user something."""
    [ann] = one.engine.get_graph(sid).resident_ids
    await one.service.seat_guest(ann, guest_id=GUEST, name="claude")
    asked = {"title": "Which size?"}
    await one.service.guest_request(GUEST, verb="ask_user", body=asked)
    await wait_until(lambda: _asks(mirror), what="the question in the mirror")


def _asks(session: Path) -> bool:
    return bool(read_session_meta(session).get("open_questions", {}).get("claude"))


def _has_picture(session: Path) -> bool:
    return (artifacts_folder(session) / PICTURE).is_file()


@pytest.mark.parametrize("away", [False, True])
async def test_the_conversation_of_a_worker_comes_back_whole(
    tmp_path, monkeypatch, away
):
    """Until its days are over the worker keeps its copy, runs it no more, and what it
    sends brings nothing back by itself, also after a restart of the host. An agent from
    outside that sat and asked in it does so no more."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        sid, there, mirror = await _session_with_picture(one)
        await _guest_asks(one, sid, mirror)
        if away:
            await one.leave()
        answer = (await one.http.delete(f"/sessions/{sid}")).json()
        assert answer["aside"] and not answer["node_waits"]
        assert not mirror.exists() and there.exists()
        if away:
            await one.restart_host()
            await one.come_back()
        await wait_until(lambda: not one.engine.list_graphs())
        await asyncio.sleep(0.3)
        assert not mirror.exists() and there.exists() and _has_picture(there)
        assert waiting_copies(one.sessions) == []

        asked = {"ids": [answer["aside"]]}
        back = (await one.http.post("/sessions/deleted/restore", json=asked)).json()
        assert [row["name"] for row in back["restored"]] == [sid]
        assert mirror.exists() and _has_picture(mirror)
        assert one.service.mirror.path_of(sid) == mirror
        assert not one.service.mirror.is_deleted(sid)
        assert not _asks(mirror)
        resumed = await one.http.post(f"/sessions/{sid}/resume", json={"on_node": "w1"})
        assert resumed.status_code == 200, resumed.text
        [graph] = (await one.service.runtime_graph_snapshot(now=True))["graphs"]
        assert [creature["name"] for creature in graph["creatures"]] == ["ann"]
        there = Path(one.engine._session_stores[sid].path)

        asked = {"ids": [(await one.http.delete(f"/sessions/{sid}")).json()["aside"]]}
        await one.http.post("/sessions/deleted/delete", json=asked)
        await wait_until(lambda: not there.exists())
        await wait_until(lambda: waiting_copies(one.sessions) == [])
        assert not mirror.exists() and not _has_picture(there)
