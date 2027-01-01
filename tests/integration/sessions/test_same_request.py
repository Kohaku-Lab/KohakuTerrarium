"""What a model gets to read again after a session went on somewhere else.

The witness is the service: whole request bodies, and over a socket also what the
service held by itself. A prompt cache applies to the same bytes from the beginning.
"""

import asyncio
import base64
import io
import json
from collections.abc import Awaitable, Callable
from contextlib import aclosing
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from kohakuterrarium import Terrarium, TextChunk
from kohakuterrarium.llm.anthropic.provider import AnthropicProvider
from kohakuterrarium.llm.codex import provider as codex
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.session.history.paging import page_events
from kohakuterrarium.session.history.replay import replay_conversation
from kohakuterrarium.session.search.blocks import extract_blocks
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.files.bring_in import import_session_file
from tests.helpers.models.recording_service import (
    Asked,
    RecordingService,
    recording_service,
)
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.real_llm_provider

CONFIG = """
name: keeper
system_prompt: You keep the house.
tool_format: native
tools: [read, tree]
subagents: [explore]
plugins:
  - {name: house, type: custom, module: ./house.py, class: House}
input: {type: none}
output: {type: none}
"""
PLUGIN = """
from kohakuterrarium.modules.plugin.base import BasePlugin


class House(BasePlugin):
    name = "house"

    def get_prompt_content(self, context):
        return "## House rules\\n\\nWipe your feet."
"""
# A tool that ends when it is told to, and a turn that opens with such an end.
GATE = """
import asyncio

from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult


class Gate(BaseTool):
    tool_name = "gate"
    description = "Waits at a gate."
    execution_mode = ExecutionMode.DIRECT
    supports_background = True
    gates = {}
    waiting = None

    def get_parameters_schema(self):
        return {"type": "object", "properties": {"name": {"type": "string"}}}

    async def _execute(self, args, **kwargs):
        gate = self.gates.setdefault(args["name"], asyncio.Event())
        await gate.wait()
        return ToolResult(output=f"Through {args['name']}.", exit_code=0)


class Opener(BasePlugin):
    name = "opener"

    async def on_event(self, event):
        for name, gate in Gate.gates.items():
            if f"Opens {name}" in event.get_text_content():
                gate.set()
                while not Gate.waiting():
                    await asyncio.sleep(0.001)
"""
WITH_GATE = CONFIG.replace(
    "tools: [read, tree]",
    "tools: [read, tree, {name: gate, type: custom, module: ./gate.py, class: Gate}]",
).replace(
    "input:",
    "  - {name: opener, type: custom, module: ./gate.py, class: Opener}\ninput:",
)
NEVER_TOLD = {"one", "two", "cut", "stopped"}
APIS = ["chat", "messages", "responses", "socket"]


def _provider(api: str, url: str) -> Any:
    match api:
        case "chat":
            return OpenAIProvider(api_key="k", base_url=f"{url}/v1", model="m")
        case "messages":
            return AnthropicProvider(api_key="k", base_url=url, model="claude-test")
        case _:
            return codex.CodexOAuthProvider(websocket_mode=api == "socket")


def _picture() -> str:
    buffer = io.BytesIO()
    Image.new("RGB", (30, 20), (9, 200, 30)).save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


async def _live(engine: Terrarium, creature: Any) -> None:
    """Tools, a compaction, a sub-agent and pictures; the last turn is plain."""
    agent = creature.agent

    async def turn(said: Any) -> None:
        result = await agent.run(said)
        assert result.status == "ok", result.error
        await agent.wait_until_settled()

    await turn("Hello there")
    await turn('CALL read {"path": "a.txt"}\nCALL tree {}')
    agent.compact_manager.config.keep_recent_turns = 1
    assert agent.compact_manager.trigger_compact()
    await agent.compact_manager.wait_for_current()
    await turn('CALL explore {"task": "Look around."}')
    shown = {"type": "image_url", "image_url": {"url": _picture(), "detail": "low"}}
    note = {"name": "note.txt", "content": "A NOTE\n", "is_inline": True}
    given = {"type": "file", "file": note}
    await turn([{"type": "text", "text": "What is this?"}, shown, given])
    await turn('CALL read {"path": "p.png"}')
    await turn("And now?")


async def _start(
    folder: Path, api: str, url: str, config: str = CONFIG
) -> tuple[Terrarium, Any]:
    work = folder / "work"
    work.mkdir()
    (work / "a.txt").write_text("CONTENT OF A\n", encoding="utf-8")
    (work / "p.png").write_bytes(base64.b64decode(_picture().partition(",")[2]))
    (folder / "house.py").write_text(PLUGIN, encoding="utf-8")
    (folder / "keeper.yaml").write_text(config, encoding="utf-8")
    other = CONFIG.replace("keeper", "other").replace("keep the house", "look")
    (folder / "other.yaml").write_text(other, encoding="utf-8")
    engine = Terrarium(session_dir=str(folder / "sessions"))
    creature = await engine.add_creature(
        str(folder / "keeper.yaml"), llm=_provider(api, url), pwd=str(work)
    )
    return engine, creature


def _same(asked: Asked) -> tuple[str, list[str]]:
    """The head and the rows of a request, without marks that move with its end."""
    rows = json.loads(json.dumps(asked.rows))
    for row in rows:
        for part in row.get("content") or ():
            if isinstance(part, dict):
                part.pop("cache_control", None)
        if row.get("type") == "message":
            del row["type"]
    return json.dumps(asked.head, indent=1), [json.dumps(row) for row in rows]


def _goes_on(before: Asked, after: Asked) -> None:
    head, rows = _same(before)
    head_after, rows_after = _same(after)
    assert head_after == head
    assert rows_after[: len(rows)] == rows
    assert len(rows_after) > len(rows)


async def _again(service: RecordingService, api: str, saved: Path) -> Asked:
    """The first request of the session once it is continued."""
    known = len(service.asked)
    engine = await Terrarium.resume(str(saved), llm=_provider(api, service.url))
    [creature] = engine.list_creatures()
    result = await creature.agent.run("One more.")
    assert result.status == "ok", result.error
    await engine.shutdown()
    assert not service.asked[known].goes_on
    return service.asked[known]


@pytest.fixture
def signed_in(monkeypatch):
    CodexTokens("access", "refresh", 4e9, account_id="account").save()
    return lambda url: monkeypatch.setattr(codex, "CODEX_BASE_URL", f"{url}/codex")


def _forked(saved: Path, name: str, last_turn: int) -> Path:
    store = SessionStore(saved)
    at = max(
        event["event_id"]
        for event in store.get_events("keeper")
        if (event.get("turn_index") or 0) <= last_turn
    )
    child = saved.with_name(f"{name}.kohakutr")
    store.fork(str(child), at_event_id=at).close()
    store.close()
    return child


@pytest.mark.parametrize("api", APIS)
async def test_a_session_begins_as_before_wherever_it_goes_on(
    tmp_path: Path, api: str, signed_in: Callable[[str], None]
):
    with recording_service() as service:
        signed_in(service.url)
        engine, creature = await _start(tmp_path, api, service.url)
        await _live(engine, creature)
        await engine.shutdown()
        mine = service.of("You keep the house")
        last = mine[-1]
        for part in ("CONTENT OF A", "Look around", "Answer", "image"):
            assert part in last.text()
        assert last.goes_on == (api == "socket")

        [saved] = (tmp_path / "sessions").glob("*.kohakutr")
        name = import_session_file(saved, tmp_path / "elsewhere")
        [imported] = (tmp_path / "elsewhere").glob(f"{name}*.kohakutr")
        whole = _forked(saved, "whole", 6)
        # In a turn that called a tool, after the one with the sub-agent.
        shorter = _forked(saved, "shorter", 4)
        # Before the oldest saved conversation there is, which has a compaction.
        after_agent = _forked(_log_alone(saved, "bare"), "after_agent", 3)
        fork_of_a_fork = _forked(whole, "again", 6)

        _goes_on(last, await _again(service, api, imported))
        _goes_on(last, await _again(service, api, _log_alone(saved, "alone")))
        _goes_on(last, await _again(service, api, whole))
        _goes_on(last, await _again(service, api, fork_of_a_fork))
        fourth = next(one for one in mine if "What is this?" in str(one.rows[-1]))
        _goes_on(fourth, await _again(service, api, shorter))
        third = next(one for one in mine if "completed]" in str(one.rows[-1]))
        _goes_on(third, await _again(service, api, after_agent))
        _goes_on(last, await _again(service, api, saved))


@pytest.mark.parametrize("api", ["chat", "socket"])
async def test_a_creature_that_joins_another_keeps_its_place_in_the_cache(
    tmp_path: Path, api: str, signed_in: Callable[[str], None]
):
    with recording_service() as service:
        signed_in(service.url)
        engine, creature = await _start(tmp_path, api, service.url)
        await creature.agent.run("Hello there")
        other = await engine.add_creature(
            str(tmp_path / "other.yaml"), llm=_provider(api, service.url)
        )
        changes: list[Callable[..., Awaitable[Any]]] = [
            engine.connect,
            engine.disconnect,
        ]
        for change in changes:
            before = service.of("You keep the house")[-1]
            await change(creature, other, channel="talk")
            await creature.agent.run("Still there?")
            _goes_on(before, service.of("You keep the house")[-1])
        await engine.shutdown()


@pytest.mark.parametrize("api", ["responses", "socket"])
async def test_reasoning_that_the_service_cannot_read_is_left_out(
    tmp_path: Path, api: str, signed_in: Callable[[str], None]
):
    with recording_service() as service:
        signed_in(service.url)
        engine, creature = await _start(tmp_path, api, service.url)
        await creature.agent.run('CALL read {"path": "a.txt"}\nCALL tree {}')
        await engine.shutdown()
        [saved] = (tmp_path / "sessions").glob("*.kohakutr")

        service.reads_sealed = False
        asked = await _again(service, api, saved)
        assert service.refused == 1
        assert "sealed" not in asked.text()
        assert "CONTENT OF A" in asked.text()


def _log_alone(saved: Path, name: str) -> Path:
    """A copy of the session without a saved conversation."""
    copy = saved.with_name(f"{name}.kohakutr")
    copy.write_bytes(saved.read_bytes())
    store = SessionStore(copy)
    store.lines.remove("keeper")
    store.close()
    return copy


def _shown(saved: Path) -> dict[str, str]:
    """What each reader of the session makes of it, as text."""
    store = SessionStore.open_to_read(saved)
    events = store.get_events("keeper")
    page = page_events(store, "keeper", session_id="s", limit=500)

    def own(rows: list[dict]) -> list[dict]:
        """Without what a new branch repeats of an earlier one."""
        return [row for row in rows if not row.get("carried")]

    shown = {
        "page": own(page["items"]),
        "export": replay_conversation(events),
        "search": [block.content for block in extract_blocks("keeper", own(events))],
    }
    store.close(update_status=False)
    return {name: json.dumps(rows, default=str) for name, rows in shown.items()}


async def _work(creature: Any, rerun: bool) -> None:
    """Jobs whose ends reach the model in every way there is."""
    agent = creature.agent
    gate = type(agent.registry.get_tool("gate"))
    gate.waiting, gates = staticmethod(lambda: agent.waiting_events), gate.gates

    def call(**args: Any) -> str:
        return f"CALL gate {json.dumps(args)}"

    async def opened(name: str) -> None:
        await wait_until(lambda: name in gates, what=f"gate {name}")

    # In the background, and beside a slower call of the same answer.
    await agent.run('CALL explore {"task": "Look around."}')
    await agent.wait_until_settled()
    look = 'CALL explore {"task": "Look here.", "run_in_background": false}'
    both = asyncio.create_task(agent.run(f"{call(name='slow')}\n{look}"))
    await opened("slow")
    gates["slow"].set()
    await both

    # Moved to the background by a message, and told in the next turn's first message.
    moved = asyncio.create_task(agent.run(call(name="moved")))
    await opened("moved")
    await agent.inject_input("Meanwhile?")
    await moved
    await agent.inject_input("Opens moved, and now?")
    await agent.wait_until_settled()
    if rerun:
        await agent.regenerate_last_response()
        await agent.wait_until_settled()

    # Told between two calls of a turn, which is then answered again or edited.
    for beside, last in (("again", "one"), ("edited", "two")) if rerun else ():
        await agent.run(call(name=beside, run_in_background=True))
        await opened(beside)
        turn = asyncio.create_task(agent.run(call(name=last)))
        await opened(last)
        gates[beside].set()
        gates[last].set()
        await turn
        await agent.wait_until_settled()
        if beside == "again":
            await agent.regenerate_last_response()
        else:
            at = agent.controller.conversation.find_last_user_index()
            await agent.edit_and_rerun(at, "Something else.")
        await agent.wait_until_settled()

    # Stopped in the middle of an answer, and of one whose call in the text runs already.
    async with aclosing(agent.run_stream("TAKE YOUR TIME")) as told:
        async for event in told:
            if isinstance(event, TextChunk):
                agent.interrupt()
    await agent.wait_until_settled()
    if not rerun:
        cut = asyncio.create_task(agent.run(f"TAKE YOUR TIME\n{call(name='cut')}"))
        await opened("cut")
        agent.interrupt()
        await cut
        await agent.wait_until_settled()

    # Stopped by the user.
    stopped = asyncio.create_task(agent.run(call(name="stopped")))
    await opened("stopped")
    agent.interrupt()
    await stopped
    await agent.wait_until_settled()
    await agent.run("Go on.")


@pytest.mark.parametrize("tool_format", ["native", "bracket"])
async def test_the_log_alone_tells_of_jobs_as_the_model_heard(
    tmp_path: Path, tool_format: str
):
    with recording_service() as service:
        config = WITH_GATE.replace("native", tool_format)
        (tmp_path / "gate.py").write_text(GATE, encoding="utf-8")
        engine, creature = await _start(tmp_path, "chat", service.url, config)
        await _work(creature, rerun=tool_format == "native")
        await engine.shutdown()
        last = service.of("You keep the house")[-1]
        [saved] = (tmp_path / "sessions").glob("*.kohakutr")

        said = last.text()
        assert said.index("Through moved.") < said.index("Opens moved")
        for name in creature.agent.registry.get_tool("gate").gates.keys() - NEVER_TOLD:
            assert said.count(f"Through {name}.") == 1
        for reader, text in _shown(saved).items():
            assert text.count("Through moved.") == 1, reader
        _goes_on(last, await _again(service, "chat", _log_alone(saved, "alone")))
        _goes_on(last, await _again(service, "chat", saved))
