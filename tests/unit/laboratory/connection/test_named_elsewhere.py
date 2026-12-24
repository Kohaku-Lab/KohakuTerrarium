"""A person names a session of another machine here; what the machine sends keeps the name."""

import asyncio
from pathlib import Path

import pytest

from kohakuterrarium.api.routes.persistence import summary_edit
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.studio.sessions import lifecycle
from tests.helpers.host_and_worker import host_and_worker
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


@pytest.mark.parametrize("away", [False, True], ids=["connected", "away"])
async def test_a_title_stands_whatever_its_machine_sends_later(
    tmp_path, monkeypatch, away
):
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
