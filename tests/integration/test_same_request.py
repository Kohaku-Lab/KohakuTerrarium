"""What a model gets to read again after a session went on somewhere else.

The witness is the service: whole request bodies, and over a socket also what the
service held by itself. A prompt cache applies to the same bytes from the beginning.
"""

import base64
import io
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from kohakuterrarium import Terrarium
from kohakuterrarium.llm.anthropic.provider import AnthropicProvider
from kohakuterrarium.llm.codex import provider as codex
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.import_file import import_session_file
from tests.helpers.recording_service import (
    Asked,
    RecordingService,
    recording_service,
)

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
    await turn([{"type": "text", "text": "What is this?"}, shown])
    await turn('CALL read {"path": "p.png"}')
    await turn("And now?")


async def _start(folder: Path, api: str, url: str) -> tuple[Terrarium, Any]:
    work = folder / "work"
    work.mkdir()
    (work / "a.txt").write_text("CONTENT OF A\n", encoding="utf-8")
    (work / "p.png").write_bytes(base64.b64decode(_picture().partition(",")[2]))
    (folder / "house.py").write_text(PLUGIN, encoding="utf-8")
    (folder / "keeper.yaml").write_text(CONFIG, encoding="utf-8")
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
        fork_of_a_fork = _forked(whole, "again", 6)

        _goes_on(last, await _again(service, api, imported))
        _goes_on(last, await _again(service, api, whole))
        _goes_on(last, await _again(service, api, fork_of_a_fork))
        fourth = next(one for one in mine if "What is this?" in str(one.rows[-1]))
        _goes_on(fourth, await _again(service, api, shorter))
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
