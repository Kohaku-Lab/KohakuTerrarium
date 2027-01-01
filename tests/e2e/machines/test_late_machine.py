"""E2E journeys: a team has a member on a machine that answers late, what is ordered
meanwhile holds, and a picture is chosen for a creature that runs on another machine.

Host and workers are real; the only seam is the model.
"""

import asyncio
import json
from functools import partial
from pathlib import Path

import httpx
import pytest
import websockets
from kohakutui import App

from kohakuterrarium.api.routes.catalog.creatures import scan
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.studio.attach import io_cluster
from kohakuterrarium.terminal.ktui.remote.servers import running_everywhere
from kohakuterrarium.terminal.ktui.start.launcher import pick_running
from kohakuterrarium.terrarium.multi_node import late
from kohakuterrarium.terrarium.service.node import calls
from tests.e2e.machines._lab_harness import (
    RealLabHost,
    RealLabWorker,
    install_scripted_llm,
)
from tests.helpers.network.ports import OWN_CONNECTIONS
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(120)

# What answers while a machine is silent has nothing to wait for; so long at most.
PATIENCE = 45.0


def answers_only_when(worker, allowed: asyncio.Event) -> None:
    """The machine is connected, but nothing it is asked is answered before ``allowed``."""
    there = worker.client._app_extensions
    for name, handler in list(there.items()):

        async def held(message, handler=handler):
            await allowed.wait()
            return await handler(message)

        there[name] = held


class SlowMachine:
    """Its answers take ``seconds``; those to a chat that opens come when it ``opens``."""

    def __init__(self, worker) -> None:
        self.seconds, self.refused = 0.0, 0
        self.opens = asyncio.Event()
        there = worker.client._app_extensions
        for name, handler in list(there.items()):
            there[name] = partial(self._held, handler)

    async def _held(self, handler, message):
        if message.type == "stream_start" and not self.opens.is_set():
            self.refused += 1
            await self.opens.wait()
        if self.seconds:
            await asyncio.sleep(self.seconds)
        return await handler(message)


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


async def terminal_says(url: str) -> str:
    """The list of what runs, as ``kt attach`` shows it."""
    app = App(backend="test", size=(100, 24), interrupt="event")
    picked = asyncio.create_task(pick_running(url, await running_everywhere(url), app))
    try:
        await wait_until(lambda: "Attach" in "\n".join(app.screen()), what="the list")
        shown = "\n".join(app.screen())
        app.inject({"key": "esc"})
        assert await asyncio.wait_for(picked, PATIENCE) is None
        return shown
    finally:
        picked.cancel()


async def test_a_team_is_used_while_one_of_its_machines_is_late(home, monkeypatch):
    monkeypatch.setattr(late, "CURRENT_SECONDS", 0.5)
    monkeypatch.setattr(late, "SOON_SECONDS", 0.2)
    monkeypatch.setattr(late, "AGAIN_SECONDS", 0.05)
    allowed = asyncio.Event()
    allowed.set()
    async with (
        RealLabHost(home) as host,
        RealLabWorker("quick", host.lab_ws_url, home / "quick"),
        RealLabWorker("slow", host.lab_ws_url, home / "slow") as slow,
        httpx.AsyncClient(
            base_url=host.http_base, timeout=60, limits=OWN_CONNECTIONS
        ) as http,
    ):
        engine = host.host_engine
        await host._wait_for(lambda: len(engine.alive_clients()) == 2, "the machines")
        answers_only_when(slow, allowed)
        url = host.http_base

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
            async with asyncio.timeout(PATIENCE):
                while "slow: last known" not in (said := await terminal_says(url)):
                    await asyncio.sleep(0.05)
            assert "is away" not in said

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

        # A machine that left is away, not late.
        dog = await start("dog", "slow")
        [session, *_] = [one for one in await running() if "ant" in await names(one)]
        joined = {"sender": ant, "receiver": dog, "channel": "wide"}
        await ask(http, "POST", f"/sessions/topology/{session}/connect", **joined)
        assert "is away" not in await terminal_says(url)
        await slow.client.stop()
        await host._wait_for(
            lambda: engine.alive_clients() == {"quick"}, "one to leave"
        )
        said = await terminal_says(url)
        assert "slow is away" in said and "last known" not in said


async def test_what_is_ordered_while_a_machine_is_late_holds(home, monkeypatch):
    monkeypatch.setattr(late, "SOON_SECONDS", 0.1)
    monkeypatch.setattr(late, "AGAIN_SECONDS", 0.02)
    monkeypatch.setattr(calls, "STREAM_START_SECONDS", 0.5)
    monkeypatch.setattr(io_cluster, "OPEN_AGAIN_SECONDS", 0.05)
    async with (
        RealLabHost(home) as host,
        RealLabWorker("quick", host.lab_ws_url, home / "quick"),
        RealLabWorker("slow", host.lab_ws_url, home / "slow") as slow,
        httpx.AsyncClient(
            base_url=host.http_base, timeout=60, limits=OWN_CONNECTIONS
        ) as http,
    ):
        engine = host.host_engine
        await host._wait_for(lambda: len(engine.alive_clients()) == 2, "the machines")
        machine = SlowMachine(slow)

        async def start(name: str, node: str) -> tuple[str, str]:
            made = await ask(
                http,
                "POST",
                "/sessions/active/creature",
                config_path=a_creature(home, name),
                on_node=node,
            )
            return made["session_id"], made["creatures"][0]["creature_id"]

        async def channels() -> set[str]:
            rows = await ask(http, "GET", f"{topology}/channels")
            return {row["name"] for row in rows}

        async def in_time(fits) -> None:
            async with asyncio.timeout(PATIENCE):
                while not await fits():
                    await asyncio.sleep(0.05)

        (session, ant), (part, cat) = await start("ant", "quick"), await start(
            "cat", "slow"
        )
        named = f"/sessions/active/terrariums/{session}/rename"
        await ask(http, "POST", named, name="Harbour")
        topology = f"/sessions/topology/{session}"

        # The team is called as the user called it last, also where that comes late.
        machine.seconds = 0.3
        joined = {"sender": ant, "receiver": cat, "channel": "wide"}
        await ask(http, "POST", f"{topology}/connect", **joined)
        await ask(http, "POST", named, name="Lighthouse")

        async def is_called_so() -> bool:
            return slow.engine._session_stores[part].meta["name"] == "Lighthouse"

        await in_time(is_called_so)

        # A creature there that nobody has listed yet is found by its id, and a channel
        # that only the machine has gets its new name.
        dog = await slow.engine.add_creature(AgentConfig(name="dog"), graph=part)
        await slow.engine.connect(cat, dog.creature_id, channel="own")
        await ask(http, "POST", f"{topology}/channels/own/rename", name="mine")
        assert {"wide", "mine"} <= set(slow.engine.get_graph(part).channels)
        assert "own" not in slow.engine.get_graph(part).channels

        async def shows_the_new_name() -> bool:
            return {"wide", "mine"} <= (
                there := await channels()
            ) and "own" not in there

        await in_time(shows_the_new_name)
        whole = f"/sessions/active/{session}"
        await ask(http, "DELETE", f"{whole}/creatures/{dog.creature_id}")
        assert dog.creature_id not in slow.engine._creatures

        # The chat goes on while the stream of the late one does not open.
        base = host.http_base.replace("http", "ws")
        chat = f"{base}/ws/sessions/{session}/creatures/{ant}/chat"
        async with websockets.connect(chat, open_timeout=PATIENCE) as ws:

            async def say(whom: str, words: str) -> None:
                said = {"type": "input", "content": words, "target": whom}
                await ws.send(json.dumps({**said, "event_id": words}))

            async def comes(kind: str, source: str | None = None) -> None:
                async with asyncio.timeout(PATIENCE):
                    while True:
                        frame = json.loads(await ws.recv())
                        if (frame["type"], frame.get("source")) == (kind, source):
                            return

            async def cat_has_answered() -> bool:
                turns = slow.engine._session_stores[part].get_events("cat")
                return any(turn["type"] == "processing_end" for turn in turns)

            async def was_tried_again() -> bool:
                return machine.refused > 1

            await in_time(was_tried_again)
            await say(ant, "Hello ant")
            await comes("text", "ant")

            # What the late one answers before its stream opens is in the history, which
            # the client is told to read again; from then on it hears it at once.
            await say(cat, "Hello cat")
            await in_time(cat_has_answered)
            machine.opens.set()
            await comes("attached")
            history = await ask(
                http, "GET", f"/sessions/{session}/creatures/{cat}/history"
            )
            assert [
                event["content"]
                for event in history["events"]
                if event["type"] in ("user_message", "text_chunk")
            ] == ["Hello cat", "Fine."]
            await say(cat, "And now?")
            await comes("text", "cat")
        assert set(slow.engine._creatures) == {cat}
        assert (await ask(http, "GET", whole))["name"] == "Lighthouse"

        # What is removed there is shown no more, although it never answers in time: not
        # the first creature of a session, and not the session after its last one.
        alone, fox = await start("fox", "slow")
        there = f"/sessions/active/{alone}/creatures"
        more = {"name": "owl", "config_path": a_creature(home, "owl")}
        owl = (await ask(http, "POST", there, **more))["creature_id"]

        async def is_left(*names: str) -> bool:
            rows = await ask(http, "GET", "/sessions/active")
            if alone not in {row["session_id"] for row in rows}:
                return not names
            session = await ask(http, "GET", f"/sessions/active/{alone}")
            return [one["name"] for one in session["creatures"]] == [*names]

        await in_time(partial(is_left, "fox", "owl"))
        await ask(http, "DELETE", f"{there}/{fox}")
        await in_time(partial(is_left, "owl"))
        await ask(http, "DELETE", f"{there}/{owl}")
        await in_time(is_left)
        listed = await ask(http, "GET", "/sessions/open")
        assert alone not in {
            one["runtime_id"] for one in listed if one["status"] == "running"
        }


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
        httpx.AsyncClient(
            base_url=host.http_base, timeout=60, limits=OWN_CONNECTIONS
        ) as http,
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
