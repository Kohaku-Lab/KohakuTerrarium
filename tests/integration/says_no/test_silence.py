"""Integration tests for a model service that takes a request and says nothing.

A creature with a real provider asks a service on this computer that is silent,
gives signs of life, thinks and answers when the test says so. The clock is the
test's own, so the long waits take no time.
"""

import asyncio
import json
from contextlib import asynccontextmanager

import yaml

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.resolve import save_backend, save_profile
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset
from kohakuterrarium.llm.stream.signs import Sign, tell_again, tell_sign
from kohakuterrarium.studio.node.attach.event_stream import session_info_frame
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.clock import FakeClock
from kohakuterrarium.testing.llm_seam import real_llm_providers
from tests.helpers.waiting import wait_until
from tests.unit._fakes.package_backend import (
    install_harness_package,
    kt_home,  # noqa: F401
)

PING = b": keep-alive\n\n"


def _piece(delta: dict, end: str | None = None) -> bytes:
    choice = {"index": 0, "delta": delta, "finish_reason": end}
    head = {"id": "c", "object": "chat.completion.chunk", "created": 1, "model": "m"}
    return f"data: {json.dumps(head | {'choices': [choice]})}\n\n".encode()


class _Service:
    """Each request waits in ``asked`` for what the test sends."""

    def __init__(self) -> None:
        self.asked: list[asyncio.StreamWriter] = []
        self.url = ""

    async def refuse(self, nth: int) -> None:
        """The service is too busy for this request."""
        self.asked[nth].write(b"HTTP/1.1 503 Busy\r\ncontent-length: 0\r\n\r\n")
        self.asked[nth].close()

    async def _take(self, reader, writer) -> None:
        head = (await reader.readuntil(b"\r\n\r\n")).decode().lower()
        if "content-length:" in head:
            size = int(head.split("content-length:")[1].split("\r\n")[0])
            await reader.readexactly(size)
        if "/chat/completions" in head:
            self.asked.append(writer)
            return
        writer.write(b"HTTP/1.1 404 No\r\ncontent-length: 0\r\n\r\n")
        writer.close()

    async def begin(self, nth: int) -> None:
        """The head of the answer, which says nothing yet."""
        self.asked[nth].write(
            b"HTTP/1.1 200 OK\r\ncontent-type: text/event-stream\r\n"
            b"connection: close\r\n\r\n"
        )

    async def end(self, nth: int, *pieces: bytes) -> None:
        for piece in (*pieces, b"data: [DONE]\n\n"):
            self.asked[nth].write(piece)
        self.asked[nth].close()


@asynccontextmanager
async def _silent_service():
    service = _Service()
    server = await asyncio.start_server(service._take, "127.0.0.1", 0)
    host, port = server.sockets[0].getsockname()
    service.url = f"http://{host}:{port}/v1"
    try:
        yield service
    finally:
        for writer in service.asked:
            writer.close()
        server.close()


def _creature_of(url: str, folder) -> str:
    save_backend(LLMBackend(name="relay", backend_type="openai", base_url=url))
    save_api_key("relay", "any")
    save_profile(
        LLMPreset(name="one", provider="relay", model="one", max_context=100_000)
    )
    config = {
        "name": "alice",
        "system_prompt": "You are alice.",
        "controller": {"llm": "relay/one", "tool_format": "native"},
        "subagents": [{"name": "explore", "type": "builtin"}],
        "input": {"type": "none"},
    }
    (folder / "alice").mkdir()
    (folder / "alice" / "config.yaml").write_text(yaml.safe_dump(config), "utf-8")
    return str(folder / "alice")


async def test_a_silent_service_is_told_until_it_answers(tmp_path):
    with real_llm_providers():
        async with _silent_service() as service, Terrarium() as engine:
            config = _creature_of(service.url, tmp_path)
            creature = await engine.add_creature(config, pwd=str(tmp_path))
            clock = creature.agent.outage.clock = FakeClock(1_700_000_000.0)

            def told() -> list[tuple[str, str]]:
                """As somebody who attaches now reads it."""
                silence = session_info_frame(creature)["silence"]
                return [(one["how"], one["job"][:13]) for one in silence]

            async def is_asked(times: int) -> None:
                await wait_until(lambda: len(service.asked) == times, timeout=20)
                await wait_until(lambda: clock.waiters, timeout=20)

            async def wait(seconds: float, says: list) -> None:
                async def settled() -> None:
                    await asyncio.sleep(0)

                await clock.advance(seconds, settled)
                await wait_until(lambda: told() == says, timeout=20, what=str(says))

            # A busy service is asked again within the request, which is told at once.
            turn = asyncio.create_task(creature.agent.run("look around"))
            await is_asked(1)
            await service.refuse(0)
            await wait_until(lambda: len(service.asked) == 2, timeout=20)
            await wait(0, [("again", "")])
            [again] = session_info_frame(creature)["silence"]
            assert (again["try"], again["of"], again["service"]) == (1, 3, "relay")
            service.asked.pop(0)
            await service.begin(0)
            service.asked[0].write(PING)
            await wait(0, [])
            creature.agent.interrupt()
            await turn
            service.asked.pop(0)

            turn = asyncio.create_task(creature.agent.run("look around"))
            await is_asked(1)
            await wait(19, [])
            await wait(2, [("silent", "")])
            assert not turn.done()

            # Keep-alives, then thinking, and a call that ends the wait.
            await service.begin(0)
            service.asked[0].write(PING)
            await wait(0, [("works", "")])
            service.asked[0].write(_piece({"reasoning_content": "Hm."}))
            await wait(0, [("thinks", "")])
            task = json.dumps({"task": "read it all", "run_in_background": False})
            call = {"name": "explore", "arguments": task}
            row = {"index": 0, "id": "c1", "type": "function", "function": call}
            calls = _piece({"tool_calls": [row]}), _piece({}, "tool_calls")
            await service.end(0, *calls)

            # The request of the sub-agent is told with its job.
            await is_asked(2)
            assert told() == []
            await wait(21, [("silent", "agent_explore")])
            await service.begin(1)
            await service.end(1, _piece({"content": "All read."}), _piece({}, "stop"))

            # Nobody asked again, and a stop leaves nothing behind.
            await is_asked(3)
            await wait(21, [("silent", "")])
            creature.agent.interrupt()
            await turn
            assert told() == [] and len(service.asked) == 3


async def test_a_creature_that_another_program_runs_is_told_the_same(tmp_path, kt_home):
    """Its program asks the model itself; a call of it is no silence."""
    install_harness_package(kt_home, display_name="Fake Harness")

    async def thinks(creature, inputs) -> None:
        tell_sign(Sign.THINKS)

    async def asks_again(creature, inputs) -> None:
        tell_again(1, 2)

    async def starts(creature, inputs) -> None:
        call = {"id": "1", "name": "bash", "args": {}}
        await creature.host.emit_activity("tool_start", call)

    async def ends(creature, inputs) -> None:
        call = {"id": "1", "name": "bash", "output": "done"}
        await creature.host.emit_activity("tool_done", call)

    pause = ("wait",)
    steps = [pause, thinks, pause, starts, pause, ends, pause, asks_again, pause]
    steps += [("text", "x"), pause]
    config = AgentConfig(name="ext", agent_path=tmp_path, llm_profile="fakeh/h-1")
    async with Terrarium() as engine:
        creature = await engine.add_creature(config, pwd=str(tmp_path))
        agent = creature.agent
        clock = agent.outage.clock = FakeClock(1_700_000_000.0)
        agent.queue(steps)

        async def settled() -> None:
            await asyncio.sleep(0)

        async def says(how: str | None) -> None:
            """What somebody reads 21 seconds later; then the program goes on."""

            def told() -> list:
                silence = session_info_frame(creature)["silence"]
                return [(one["service"], one["how"]) for one in silence]

            await wait_until(agent.is_parked, timeout=20)
            await asyncio.sleep(0)
            await clock.advance(21, settled)
            expected = [("Fake Harness", how)] if how else []
            await wait_until(lambda: told() == expected, timeout=20, what=str(how))
            agent.release()

        turn = asyncio.create_task(agent.run("look around"))
        for how in ("silent", "thinks", None, "silent", "again", None):
            await says(how)
        assert (await turn).text == "x"
