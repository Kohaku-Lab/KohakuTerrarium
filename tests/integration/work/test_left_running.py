"""A server that a command left running: seen with its creature, without it, and ended."""

import sys

import httpx
import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.core.config.types import AgentConfig, ToolConfigItem
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.utils.process.identity import is_running

from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(90)

LEAVES = """\
import subprocess, sys
left = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(80)"],
    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
open("pid.txt", "w").write(str(left.pid))
"""


async def test_what_a_command_left_running_has_an_owner_and_an_end(tmp_path):
    (tmp_path / "check.py").write_text(LEAVES, encoding="utf-8")
    run = f"'{sys.executable}' check.py".replace("\\", "/")
    runs = ScriptEntry("", calls=[("bash", {"command": run})])
    config = AgentConfig(
        name="web", system_prompt="x", tools=[ToolConfigItem(name="bash")]
    )
    engine = Terrarium(pwd=str(tmp_path))
    set_service(LocalTerrariumService(engine))
    web = httpx.AsyncClient(
        transport=httpx.ASGITransport(create_app()), base_url="http://kt"
    )
    try:
        first = await engine.add_creature(
            config, llm=ScriptedLLM([runs, "checked"]), io="none"
        )
        other = await engine.add_creature(
            AgentConfig(name="other", system_prompt="x"),
            llm=ScriptedLLM(["ok"]),
            io="none",
            graph=first.graph_id,
        )
        alone = await engine.add_creature(
            AgentConfig(name="alone", system_prompt="x"),
            llm=ScriptedLLM(["ok"]),
            io="none",
        )
        await first.agent.run("check the shop")
        pid = int((tmp_path / "pid.txt").read_text())

        async def listed(creature) -> list[dict]:
            answer = await web.get(f"/api/sessions/{creature.graph_id}/left-running")
            return answer.raise_for_status().json()

        [left] = await listed(first)
        assert (left["creature"], left["tool"]) == ("web", "bash")
        assert "check.py" in left["command"] and left["here"] and left["open"]
        assert await listed(alone) == []

        await engine.remove_creature(first)
        [left] = await listed(other)
        assert (left["creature"], left["here"], left["open"]) == ("web", False, True)
        await engine.remove_creature(other)
        [left] = await listed(alone)
        assert left["open"] is False and is_running(pid)

        end = f"/api/sessions/{alone.graph_id}/left-running/{left['id']}/end"
        assert (await web.post(end, params={"node": left["node"]})).status_code == 200
        await wait_until(lambda: not is_running(pid), what="the end of the program")
        assert await listed(alone) == []
        assert (await web.post(end, params={"node": left["node"]})).status_code == 404
    finally:
        for one in engine.left_running.running():
            await engine.left_running.end(one.id)
        await web.aclose()
        await engine.shutdown()
        set_service(None)
