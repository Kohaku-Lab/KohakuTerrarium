"""What a machine sends of its session keeps the name a person gave it here, and has the
times of the clock here."""

import asyncio
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.api.routes.persistence import summary_edit
from kohakuterrarium.api.routes.persistence.lists.open_sessions import open_session_rows
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory._internal import client as lab_client
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.studio.node.sessions.here import ask_here
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.utils.moment import moment
from tests.helpers.host_and_worker import host_and_worker
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


@pytest.mark.parametrize("away", [False, True], ids=["connected", "away"])
async def test_a_title_stands_whatever_its_machine_sends_later(
    tmp_path, monkeypatch, away
):
    # Of the machine whose clock is ten minutes ahead.
    clock = SimpleNamespace(time=lambda: time.time() + 600)
    monkeypatch.setattr(lab_client, "time", clock)
    async with host_and_worker(tmp_path, monkeypatch) as one:
        made = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="far"), on_node="w1"
        )
        sid, cid = made.session_id, made.creatures[0]["creature_id"]
        copy = one.sessions / "mirror" / f"{sid}.kohakutr"
        await wait_until(copy.exists, timeout=10, what="the copy")
        path = Path(one.engine.get_creature(cid).agent.session_store.path)
        if away:
            await one.leave()
        await summary_edit.put_title(
            sid,
            summary_edit.TitleBody(title="The lighthouse"),
            service=one.service,
            folders=one.folders,
        )
        if away:
            await one.come_back()
        else:
            told = await asyncio.to_thread(read_session_meta, path)
            assert told["name"] == "The lighthouse"
        # Its machine sends all it knows of the session once more, then its end.
        await one.engine.add_channel(sid, "quay")
        await lifecycle.stop_session(one.service, sid)

        def kept() -> dict:
            return read_session_meta(copy)

        await wait_until(
            lambda: kept().get("status") == "paused", timeout=10, what="end"
        )
        assert kept()["name"] == "The lighthouse"
        there = await asyncio.to_thread(read_session_meta, path)
        for key in ("created_at", "last_active"):
            ahead = moment(there[key]) - moment(kept()[key])
            assert ahead == pytest.approx(600, abs=5), key


async def test_a_wait_for_a_service_ends_at_the_time_of_the_clock_here(
    tmp_path, monkeypatch
):
    """Fault: the next try of a machine whose clock is off was always shown as now."""
    clock = SimpleNamespace(time=lambda: time.time() + 600)
    monkeypatch.setattr(lab_client, "time", clock)
    async with host_and_worker(tmp_path, monkeypatch) as one:
        far = await one.engine.add_creature(
            AgentConfig(name="far", outage={"first_wait": 3600}),
            llm=ScriptedLLM([ScriptEntry(breaks=True)]),
        )
        asked = asyncio.create_task(far.agent.run("Hi", raise_on_error=False))
        try:
            await wait_until(
                lambda: (far.turn_status() or {}).get("outage"), what="the wait"
            )
            there = far.turn_status()
            [row] = await open_session_rows(one.service, one.folders, None)
            shown = row["turn"]
            for told, seen in (
                (there["outage"]["at"], shown["outage"]["at"]),
                (there["started_at"], shown["started_at"]),
            ):
                assert moment(told) - moment(seen) == pytest.approx(600, abs=5)
        finally:
            asked.cancel()


async def test_a_team_has_one_name_on_all_its_machines(tmp_path, monkeypatch):
    """Fault: a title given to one part was not on the others, and the lists show either."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        service = one.service
        near = await lifecycle.start_creature(
            service, config=AgentConfig(name="near"), on_node="_host"
        )
        far = await lifecycle.start_creature(
            service, config=AgentConfig(name="far"), on_node="w1"
        )
        ends = [made.creatures[0]["creature_id"] for made in (near, far)]
        await service.connect(*ends, channel="quay")

        async def named() -> set[str]:
            facts = "sessions.name_fact"
            here = await ask_here(service, facts, session_id=near.session_id)
            args = {"session_id": far.session_id}
            there = await service.node_call(facts, args, node="w1")
            shown = lifecycle.get_session(service, far.session_id).name
            return {here["name"], there["name"], shown}

        async def give(session: str, title: str) -> None:
            body = summary_edit.TitleBody(title=title)
            await summary_edit.put_title(
                session, body, service=service, folders=one.folders
            )

        assert len(await named()) == 1
        await give(near.session_id, "Harbour")
        assert await named() == {"Harbour"}
        await give(far.session_id, "Lighthouse")
        assert await named() == {"Lighthouse"}
        await lifecycle.rename_session(service, far.session_id, "Pier")
        assert await named() == {"Pier"}
        # One that was away takes the name its team got meanwhile.
        await one.leave()
        await give(near.session_id, "Tide")
        await one.come_back()
        for _ in range(100):
            if await named() == {"Tide"}:
                break
            await asyncio.sleep(0.05)
        assert await named() == {"Tide"}


async def test_a_summary_is_written_again_where_the_session_runs(tmp_path, monkeypatch):
    """Fault: only the copy here had it, and the next word of the machine undid it."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        made = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="far"), on_node="w1"
        )
        sid, cid = made.session_id, made.creatures[0]["creature_id"]
        far = one.engine.get_creature(cid)
        await far.agent.run("where does the lighthouse stand")
        copy = one.sessions / "mirror" / f"{sid}.kohakutr"
        await wait_until(copy.exists, timeout=10, what="the copy")
        done = await summary_edit.post_summary_refresh(
            sid, service=one.service, folders=one.folders
        )
        assert "lighthouse" in done["summary"]["text"]
        path = Path(far.agent.session_store.path)
        for file in (path, copy):
            await wait_until(
                lambda f=file: read_session_meta(f).get("summary") == done["summary"],
                timeout=10,
                what=f"the summary in {file}",
            )
