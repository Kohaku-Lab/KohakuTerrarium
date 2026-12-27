"""A team that grows: what a change costs, and what its session keeps."""

import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from kohakuterrarium.core.config.secrets.given import give
from kohakuterrarium.core.config.types import AgentConfig, ToolConfigItem
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM

# Calls of Python functions that each creature of the team may add to a change.
CALLS_FOR_EACH = 1200
SAID_LATER = "the-moss-of-the-north"


def _config(name: str) -> AgentConfig:
    options = {"called": SAID_LATER}
    tools = [ToolConfigItem(name="read", type="builtin", options=options)]
    return AgentConfig(name=name, system_prompt="Answer.", tools=tools)


async def _calls_of(change) -> int:
    """How many Python functions this thread calls until ``change`` is done."""
    calls, before = 0, sys.getprofile()

    def count(_frame, event, _arg):
        nonlocal calls
        calls += event == "call"

    sys.setprofile(count)
    try:
        await change
    finally:
        sys.setprofile(before)
    return calls


async def test_a_team_that_grows(tmp_path):
    async with Terrarium(session_dir=tmp_path / "sessions") as engine:
        first = await engine.add_creature(
            _config("c0"), llm=ScriptedLLM(), io="headless"
        )
        graph_id = first.graph_id

        def join(number):
            return engine.add_creature(
                _config(f"c{number}"),
                graph=graph_id,
                llm=ScriptedLLM(),
                io="headless",
            )

        # The first ones load what every creature needs.
        for number in range(1, 5):
            await join(number)
        early = await _calls_of(join(5))
        for number in range(6, 25):
            await join(number)
        late = await _calls_of(join(25))
        assert (late - early) / 20 < CALLS_FOR_EACH

        # Lists tell the size of the file, and copies are made of it.
        store = engine._session_stores[graph_id]
        await store.run(lambda: None)
        path = Path(store.path)
        alone = tmp_path / "alone.kohakutr"
        alone.write_bytes(path.read_bytes())
        with closing(sqlite3.connect(alone)) as file:
            assert file.execute("PRAGMA quick_check").fetchone() == ("ok",)
        with closing(SessionStore.open_readonly(alone)) as copy:
            team = copy.meta["live_graph_manifest"]["creatures"]
            assert [one["name"] for one in team] == [f"c{n}" for n in range(26)]
        assert SAID_LATER in str(team)

        # What was no secret in the last record is one in the next.
        give("MOSS", SAID_LATER)
        await engine.checkpoint_graph(graph_id)
        assert SAID_LATER not in str(store.meta["live_graph_manifest"])
