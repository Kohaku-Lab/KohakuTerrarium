"""E2E journey: a team has a member on a machine that answers late, and a picture is
chosen for a creature that runs on another machine.

Host and workers are real; the only seam is the model.
"""

import asyncio
import json
from pathlib import Path

import httpx
import pytest
import websockets

from kohakuterrarium.api.routes.catalog.creatures import scan
from kohakuterrarium.terrarium.multi_node import late
from tests.e2e.machines._lab_harness import (
    RealLabHost,
    RealLabWorker,
    install_scripted_llm,
)

pytestmark = pytest.mark.timeout(120)

# What answers while a machine is silent has nothing to wait for; so long at most.
PATIENCE = 20.0


def answers_only_when(worker, allowed: asyncio.Event) -> None:
    """The machine is connected, but nothing it is asked is answered before ``allowed``."""
    there = worker.client._app_extensions
    for name, handler in list(there.items()):

        async def held(message, handler=handler):
            await allowed.wait()
            return await handler(message)

        there[name] = held


@pytest.fixture
def home(tmp_path, monkeypatch):
    config = tmp_path / "config"
    config.mkdir()
    (config / "api_keys.yaml").write_text("openai: not-a-key\n", encoding="utf-8")
    monkeypatch.setenv("KT_CONFIG_DIR", str(config))
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    install_scripted_llm(monkeypatch, script=["Fine."] * 20)
    return tmp_path


def a_creature(home: Path, name: str) -> str:
    folder = home / name
    folder.mkdir()
    text = f"name: {name}\nsystem_prompt: You help.\nllm_profile: openai/gpt-4-test\n"
    (folder / "config.yaml").write_text(text, encoding="utf-8")
    return str(folder)


async def ask(http, verb: str, to: str, /, **body):
    request = http.request(verb, f"/api{to}", **({"json": body} if body else {}))
    answer = await asyncio.wait_for(request, PATIENCE)
    assert answer.status_code < 400, (to, answer.text)
    return answer.json()


async def test_a_team_is_used_while_one_of_its_machines_is_late(home, monkeypatch):
    monkeypatch.setattr(late, "SOON_SECONDS", 0.2)
    monkeypatch.setattr(late, "AGAIN_SECONDS", 0.05)
    allowed = asyncio.Event()
    allowed.set()
    async with (
        RealLabHost(home) as host,
        RealLabWorker("quick", host.lab_ws_url, home / "quick"),
        RealLabWorker("slow", host.lab_ws_url, home / "slow") as slow,
        httpx.AsyncClient(base_url=host.http_base, timeout=60) as http,
    ):
        engine = host.host_engine
        await host._wait_for(lambda: len(engine.alive_clients()) == 2, "the machines")
        answers_only_when(slow, allowed)

        async def start(name: str, node: str) -> str:
            config = a_creature(home, name)
            path = "/sessions/active/agents"
            made = await ask(http, "POST", path, config_path=config, on_node=node)
            return made["agent_id"]

        async def running() -> dict[str, dict]:
            rows = await ask(http, "GET", "/sessions/active")
            return {row["session_id"]: row for row in rows}

        async def names(session: str) -> list[str]:
            whole = await ask(http, "GET", f"/sessions/active/{session}")
            return sorted(one["name"] for one in whole["creatures"])

        ant, bee = await start("ant", "quick"), await start("bee", "quick")
        cat = await start("cat", "slow")
        [part] = [one for one in await running() if "cat" in await names(one)]
        for hears, channel in ((bee, "near"), (cat, "wide")):
            [session, *_] = [
                one for one in await running() if "ant" in await names(one)
            ]
            joined = {"sender": ant, "receiver": hears, "channel": channel}
            await ask(http, "POST", f"/sessions/topology/{session}/connect", **joined)
        [session] = await running()
        assert await names(session) == ["ant", "bee", "cat"]

        allowed.clear()
        try:
            # Every page opens, and shows the late member as it was known last.
            assert list(await running()) == [session]
            assert await names(session) == ["ant", "bee", "cat"]
            topology = f"/sessions/topology/{session}"
            for path in (
                "/sessions/open",
                "/sessions/rooms",
                "/runtime/graph",
                "/nodes",
                "/audit",
                "/metrics/snapshot",
                f"/sessions/{session}/drives",
                f"{topology}/channels",
            ):
                await ask(http, "GET", path)

            # Its chat opens too: who is there answers, and the other one is waited for.
            base = host.http_base.replace("http", "ws")
            chat = f"{base}/ws/sessions/{session}/creatures/{ant}/chat"
            async with websockets.connect(chat, open_timeout=PATIENCE) as ws:

                async def say(whom: str, words: str) -> None:
                    said = {"type": "input", "content": words, "target": whom}
                    await ws.send(json.dumps({**said, "event_id": f"to-{whom}"}))

                async def until(fits) -> dict:
                    while not fits(frame := json.loads(await ws.recv())):
                        pass
                    return frame

                await say(ant, "Hello ant")
                await say(cat, "Hello cat")
                waits, answers = {}, {}

                def both(frame: dict) -> bool:
                    if frame["type"] == "input_waits":
                        waits.update(frame)
                    if frame["type"] == "text" and frame.get("source") == "ant":
                        answers.update(frame)
                    return bool(waits and answers)

                await asyncio.wait_for(until(both), PATIENCE)
                assert waits["machine"] == "slow"

                # A channel of the two others is taken away meanwhile.
                await ask(http, "DELETE", f"{topology}/channels/near")

                # Once it answers it has what was said to it, and answers that.
                allowed.set()

                def from_cat(frame: dict) -> bool:
                    return frame["type"] == "text" and frame.get("source") == "cat"

                await asyncio.wait_for(until(from_cat), PATIENCE)
        finally:
            allowed.set()

        async def apart() -> bool:
            return sorted([await names(one) for one in await running()]) == [
                ["ant", "cat"],
                ["bee"],
            ]

        async with asyncio.timeout(PATIENCE):
            while not await apart():
                await asyncio.sleep(0.05)

        # The id of the part on the late machine leads to the team, also once that part
        # is gone.
        assert await names(part) == ["ant", "cat"]
        [team] = [one for one in await running() if "ant" in await names(one)]
        await ask(http, "DELETE", f"/sessions/active/{team}/creatures/{cat}")
        assert await names(part) == ["ant"]


@pytest.fixture
def workspace(home):
    """A workspace whose creatures the server lists."""
    folder = home / "workspace"
    folder.mkdir()
    scan.set_creatures_dirs([str(folder / "creatures")])
    yield folder
    scan.set_creatures_dirs([])


async def test_a_picture_chosen_on_another_machine_is_that_of_the_creature(
    home, workspace
):
    async with (
        RealLabHost(home) as host,
        RealLabWorker("far", host.lab_ws_url, home / "far") as far,
        httpx.AsyncClient(base_url=host.http_base, timeout=60) as http,
    ):
        engine = host.host_engine
        await host._wait_for(lambda: len(engine.alive_clients()) == 1, "the machine")
        await ask(http, "POST", "/studio/workspace/open", path=str(workspace))
        name = (await ask(http, "POST", "/studio/raise/creatures"))["name"]
        faces = await ask(http, "GET", "/studio/raise/faces")
        listed = await ask(http, "GET", "/configs/creatures")
        [config] = [one["path"] for one in listed]

        async def begin(node: str) -> tuple[str, dict]:
            made = await ask(
                http,
                "POST",
                "/sessions/active/creature",
                config_path=config,
                on_node=node,
            )
            return made["session_id"], made["creatures"][0]

        async def worn(session: str) -> str:
            shown = await ask(http, "GET", f"/sessions/active/{session}")
            return shown["creatures"][0]["look"]

        here, _one = await begin("_host")
        there, one = await begin("far")
        assert await worn(here) == await worn(there) == faces[name]
        another = "onyx" if faces[name] != "onyx" else "jade"
        at = f"/sessions/active/{there}/creatures/{one['creature_id']}/look"
        await ask(http, "POST", at, look=another)
        assert await worn(there) == await worn(here) == another
        assert await ask(http, "GET", "/studio/raise/faces") == {name: another}
        assert far.engine.get_creature(one["creature_id"]).look == another
