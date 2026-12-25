"""What arrives at any step between the end of a stream and the next turn is read once.

The steps are the callbacks of the event loop, counted from the moment the model has
said its last word, so that something arrives between every two awaits of the turn's end.
"""

import asyncio
import re
from asyncio.events import Handle

import pytest

from kohakuterrarium.core.config.types import AgentConfig, ToolConfigItem
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.studio.node.attach import chat
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.llm_seam import install_llm_seam
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(120)

# An idle creature has ended its turn after fewer steps than these.
STEPS = 60


class Steps:
    """Calls ``act`` when the event loop has gone on ``wanted`` steps after ``begin``."""

    def __init__(self, monkeypatch) -> None:
        self._act, self._wanted, self._left = None, 0, 0
        run = Handle._run

        def counted(handle) -> None:
            run(handle)
            if self._left:
                self._left -= 1
                if not self._left:
                    self._act()

        monkeypatch.setattr(Handle, "_run", counted)

    def after(self, wanted: int, act) -> None:
        self._wanted, self._act = wanted, act

    def begin(self) -> None:
        self._left, self._wanted = self._wanted or self._left, 0


class Model(ScriptedLLM):
    """Calls the tool it is told to, and begins to count when it ended on "GO"."""

    def __init__(self, steps: Steps) -> None:
        super().__init__([ScriptEntry(calls=[("nap", {})])])
        self._steps = steps

    async def chat(self, messages, **options):
        async for piece in super().chat(messages, **options):
            yield piece
        if "GO" in self._last_user(self.call_log[-1]):
            self._steps.begin()

    def _find_entry(self, messages):
        told = re.search(r"CALL (\d+)", self._last_user(messages))
        if told is None or messages[-1]["role"] == "tool":
            return ScriptEntry(response="Fine.")
        nap = {"until": told[1], "run_in_background": True}
        return ScriptEntry(calls=[("nap", nap), ("ask", {"title": f"q{told[1]}"})])


class Nap(BaseTool):
    tool_name = "nap"
    description = "Nap. Use it when told to."
    execution_mode = ExecutionMode.DIRECT
    supports_background = True

    def __init__(self) -> None:
        super().__init__()
        self._over: dict[str, asyncio.Event] = {}

    def get_parameters_schema(self):
        return {"type": "object", "properties": {"until": {"type": "string"}}}

    def end(self, name: str) -> None:
        self._over.setdefault(name, asyncio.Event()).set()

    async def _execute(self, args, context=None):
        await self._over.setdefault(args["until"], asyncio.Event()).wait()
        return ToolResult(output=f"~nap{args['until']}~", exit_code=0)


@pytest.mark.parametrize("stopped", [False, True])
async def test_what_arrives_at_the_end_of_a_turn(stopped, tmp_path, monkeypatch):
    steps, nap = Steps(monkeypatch), Nap()
    install_llm_seam(monkeypatch, lambda: Model(steps))
    engine = Terrarium(served=True, session_dir=str(tmp_path))
    service = LocalTerrariumService(engine)
    creature = await engine.add_creature(
        AgentConfig(
            name="ada",
            model="scripted",
            tool_format="native",
            tools=[ToolConfigItem(name="ask", type="builtin")],
        )
    )
    agent, graph = creature.agent, creature.graph_id
    agent.add_tool(nap)
    sender = await engine.add_creature(AgentConfig(name="bob", model="x"), graph=graph)
    await engine.connect(sender, creature, channel="room")
    questions = agent.output_router.widgets.questions
    page = chat.ChatConnection(
        service,
        chat.NoClient(),
        creature,
        session_id=graph,
        called="ada",
        authority=CommandAuthority(),
    )
    page.open()
    sending = set()

    def type_(text: str) -> None:
        page.handle({"type": "input", "content": text, "event_id": text})

    def said(since: int = 0) -> str:
        messages = agent.controller.conversation.to_messages()[since:]
        return " ".join(str(m["content"]) for m in messages if m["role"] == "user")

    async def rest() -> None:
        for _ in range(3):
            await wait_until(
                lambda: not agent.is_processing and not agent.waiting_events,
                interval=0.001,
            )
            await asyncio.sleep(0.002)

    def arrive(number: int, question: str) -> None:
        if stopped:
            agent.interrupt()
        type_(f"~user{number}~")
        send = service.send_channel_message(graph, "room", f"~room{number}~")
        sending.add(asyncio.get_running_loop().create_task(send))
        nap.end(str(number))
        reply = {"action_id": "submit", "values": {"text": f"~ask{number}~"}}
        page.handle({"type": "ui_reply", "event_id": question, **reply})

    wrong = []
    try:
        for number in range(1, STEPS + 1):
            type_(f"CALL {number}")
            await wait_until(questions.open, interval=0.001, what=f"question {number}")
            await rest()
            begun = len(agent.controller.conversation.to_messages())
            question = questions.open()[0].id
            steps.after(number, lambda n=number, q=question: arrive(n, q))
            type_("GO")
            tokens = [f"~{kind}{number}~" for kind in ("user", "room", "nap", "ask")]
            try:
                await wait_until(
                    lambda: all(one in said(begun) for one in tokens),
                    timeout=5,
                    interval=0.001,
                )
            except AssertionError:
                pass
            await rest()
            read = {one: said(begun).count(one) for one in tokens}
            if set(read.values()) != {1}:
                wrong.append(f"arrived after {number} steps, read: {read}")
            last = agent.controller.conversation.to_messages()[-1]
            if last["role"] != "assistant":
                wrong.append(f"after {number} steps nothing was answered")
        store = agent.session_store
        logged = str(await store.run(store.get_events, "ada"))
        lost = [n for n in range(1, STEPS + 1) if f"~room{n}~" not in logged]
        assert not wrong and not lost, "\n".join([*wrong, f"not in the log: {lost}"])
    finally:
        await page.close()
        await engine.shutdown()
