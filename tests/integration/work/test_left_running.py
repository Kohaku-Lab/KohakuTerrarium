"""A server that a command left running: seen with its creature, without it, and ended."""

import asyncio
import os
import sys

import httpx
import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.cli.doctor.left_programs import program_lines
from kohakuterrarium.core.config.types import AgentConfig, ToolConfigItem
from kohakuterrarium.core.jobs.left_kept import LeftOnDisk
from kohakuterrarium.studio.sessions.creature.left_running import (
    end_left_running,
    left_running,
)
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.utils.process.identity import identity, is_running
from kohakuterrarium.utils.process.left import LeftEarlier, Traces

from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(90)

LEAVES = """\
import subprocess, sys
left = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(80)"],
    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
open("pid.txt", "w").write(str(left.pid))
"""

# A KT whose creature leaves a program; it ends in order, or hangs until it is ended.
KT = """\
import asyncio, sys, time
from kohakuterrarium import Terrarium
from kohakuterrarium.core.config.types import AgentConfig, ToolConfigItem
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

def tell_what_holds_it():
    for task in asyncio.all_tasks():
        task.print_stack(file=sys.stderr)

async def main(folder, run, how):
    engine = Terrarium(pwd=folder, session_dir=folder + "/sessions")
    llm = ScriptedLLM([ScriptEntry("", calls=[("bash", {"command": run})]), "checked"])
    config = AgentConfig(name="web", system_prompt="x", tools=[ToolConfigItem(name="bash")])
    creature = await engine.add_creature(config, llm=llm, io="none")
    await creature.agent.run("check the shop")
    # It is written down a moment after the command.
    await asyncio.sleep(2)
    asyncio.get_running_loop().call_later(40, tell_what_holds_it)
    print("ready", flush=True)
    if how == "hangs":
        time.sleep(60)
    await engine.shutdown()

asyncio.run(main(*sys.argv[1:]))
"""


@pytest.mark.parametrize("how", ["ends", "hangs"])
async def test_the_next_kt_lists_and_ends_what_the_last_one_left(
    tmp_path, monkeypatch, how
):
    (tmp_path / "check.py").write_text(LEAVES, encoding="utf-8")
    run = f"'{sys.executable}' check.py".replace("\\", "/")
    kt = await asyncio.create_subprocess_exec(
        *(sys.executable, "-c", KT, str(tmp_path), run, how),
        stdout=asyncio.subprocess.PIPE,
    )
    assert await kt.stdout.readuntil(b"ready")
    pid = int((tmp_path / "pid.txt").read_text())
    if how == "hangs":
        assert LeftOnDisk(tmp_path / "sessions").earlier() == []
        kt.kill()
    try:
        await asyncio.wait_for(kt.wait(), 60)
    except TimeoutError:
        pytest.fail(
            f"that KT did not end (exit code {kt.returncode}); its tasks are in its stderr"
        )

    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    await wait_until(program_lines, what="the end of that KT")
    _title, line = program_lines()
    assert "check.py" in line and "web" in line and str(pid) in line
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    service = LocalTerrariumService(engine)
    try:
        assert is_running(pid)
        [left] = await left_running(service, "another")
        assert (left["creature"], left["tool"]) == ("web", "bash")
        assert "check.py" in left["command"]
        assert (left["here"], left["open"]) == (False, False)
        assert await end_left_running(service, left["node"], left["id"]) is True
        await wait_until(lambda: not is_running(pid), what="the end of the program")
        assert await left_running(service, "another") == []
        assert program_lines() == []
    finally:
        await engine.shutdown()


def test_a_kt_that_such_a_command_started_is_not_ended_by_itself():
    me = Traces({os.getpid(): identity(os.getpid())})
    assert LeftEarlier(me).runs() is False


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
