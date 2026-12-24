"""A resumed creature's system prompt describes its current runtime."""

import json
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.session.resume.async_flow import resume_agent_async
from kohakuterrarium.session.resume.resume import resume_agent
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM

KEEP = "Always answer in French."


def _skill(name: str) -> Path:
    path = Path.home() / ".claude/skills" / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"---\nname: {name}\ndescription: {name} things\n---\nbody", encoding="utf-8"
    )
    return path


@pytest.fixture
def creature(tmp_path):
    _skill("alpha")
    folder = tmp_path / "creature"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        "name: scribe\nsystem_prompt: You are the scribe.\ninput: {type: none}\n",
        encoding="utf-8",
    )
    return folder


async def _record(creature, path, change=None, *, before_attach=False) -> str:
    """Run one turn after ``change(agent)``; return the prompt the model saw."""
    store = SessionStore(str(path))
    store.init_meta(
        session_id="s1",
        config_type="agent",
        config_path=str(creature),
        pwd=str(creature),
        agents=["scribe"],
    )
    llm = ScriptedLLM(["ok"])
    agent = await Agent.build(creature, llm=llm, io="headless", pwd=str(creature))
    if change is not None and before_attach:
        change(agent)
    agent.attach_session_store(store)
    await agent.start()
    try:
        if change is not None and not before_attach:
            change(agent)
        assert (await agent.run("hello")).ok
        return llm.call_log[-1][0]["content"]
    finally:
        await agent.stop()
        store.close()


@asynccontextmanager
async def _resumed(path, llm, entry="async", pwd=None):
    """Resume through one entry point and yield the running agent."""
    if entry == "engine":
        async with Terrarium() as engine:
            graph_id = await engine.adopt_session(path, llm=llm, pwd=pwd)
            (agent,) = (
                c.agent for c in engine._creatures.values() if c.graph_id == graph_id
            )
            yield agent
        return
    if entry == "sync":
        agent, store = resume_agent(path, pwd, llm=llm)
    else:
        agent, store = await resume_agent_async(path, pwd, llm=llm)
    await agent.start()
    try:
        yield agent
    finally:
        await agent.stop()
        store.close()


def _system(llm) -> str:
    """The one system message of the last request, which must lead it."""
    request = llm.call_log[-1]
    assert [m["role"] for m in request].count("system") == 1
    assert request[0]["role"] == "system"
    return request[0]["content"]


ENTRIES = ["sync", "async", "engine"]


@pytest.mark.parametrize("entry", ENTRIES)
async def test_removed_skill_is_not_advertised_and_additions_stay(
    creature, tmp_path, entry
):
    path = tmp_path / "s.kohakutr"
    seen = await _record(creature, path, lambda a: a.update_system_prompt(KEEP))
    assert "- `alpha`" in seen and seen.endswith(KEEP)
    (Path.home() / ".claude/skills/alpha/SKILL.md").unlink()
    _skill("beta")

    for _ in range(2):
        llm = ScriptedLLM(["ok"] * 3)
        async with _resumed(path, llm, entry) as agent:
            assert (await agent.run("again")).ok
            prompt = agent.get_system_prompt()
            assert "- `alpha`" not in prompt and "- `beta`" in prompt
            assert "You are the scribe." in prompt and prompt.count(KEEP) == 1
            # The model reads it once, in the prompt or beside a message.
            assert "You are the scribe." in _system(llm)
            assert str(llm.call_log[-1]).count("- `beta`") == 1


@pytest.mark.parametrize("before_attach", [False, True])
@pytest.mark.parametrize("entry", ENTRIES)
async def test_replaced_prompt_stays_replaced(creature, tmp_path, entry, before_attach):
    path = tmp_path / "s.kohakutr"

    def change(agent):
        agent.update_system_prompt("dropped by the replacement")
        agent.update_system_prompt("Only this.", replace=True)
        agent.update_system_prompt(KEEP)

    await _record(creature, path, change, before_attach=before_attach)
    llm = ScriptedLLM(["ok"])
    async with _resumed(path, llm, entry) as agent:
        assert (await agent.run("again")).ok
        assert _system(llm) == f"Only this.\n\n{KEEP}"


async def test_unchanged_runtime_resumes_the_same_prompt(creature, tmp_path):
    path = tmp_path / "s.kohakutr"
    seen = await _record(creature, path, lambda a: a.update_system_prompt(KEEP))
    llm = ScriptedLLM(["ok"])
    async with _resumed(path, llm) as agent:
        assert (await agent.run("again")).ok
        assert _system(llm) == seen


@pytest.mark.parametrize("prompt", ["You are the scribe.", "You work in {{ pwd }}."])
@pytest.mark.parametrize("entry", ENTRIES)
async def test_a_model_resumed_in_another_folder_hears_of_it_once(
    creature, tmp_path, entry, prompt
):
    config = {"name": "scribe", "system_prompt": prompt, "tools": ["read"]}
    (creature / "config.yaml").write_text(json.dumps(config), encoding="utf-8")
    path, other = tmp_path / "s.kohakutr", tmp_path / "other"
    other.mkdir()
    seen = await _record(creature, path)
    for _ in range(2):
        llm = ScriptedLLM(["ok"])
        async with _resumed(path, llm, entry, pwd=str(other)) as agent:
            assert (await agent.run("again")).ok
        told = [str(message["content"]) for message in llm.call_log[-1]]
        now = f"Working folder: {other.as_posix()}."
        heard = [text for text in told if now in text]
        assert heard
        # An engine adds tools, and with them the prompt is built anew.
        assert entry == "engine" or (_system(llm) == seen and len(heard) == 1)


@pytest.mark.parametrize("entry", ENTRIES)
async def test_history_rebuilt_from_events_has_the_prompt(creature, tmp_path, entry):
    path = tmp_path / "s.kohakutr"
    seen = await _record(creature, path)
    store = SessionStore(str(path))
    for table in (store.conversation, store.state):
        for key in list(table.keys()):
            name = key.decode() if isinstance(key, bytes) else key
            if table is store.conversation or "snapshot" in name:
                del table[key]
    store.close(update_status=False)
    llm = ScriptedLLM(["ok"])
    async with _resumed(path, llm, entry) as agent:
        assert (await agent.run("again")).ok
        prompt = _system(llm)
        assert "You are the scribe." in prompt and "- `alpha`" in prompt
        assert entry == "engine" or prompt == seen
        assert [m["content"] for m in llm.call_log[-1][1:]] == ["hello", "ok", "again"]


@pytest.mark.parametrize("saved", [None, "{broken", "[1]", '{"replaced": 3}'])
async def test_session_without_usable_edits_gets_the_current_prompt(
    creature, tmp_path, saved
):
    path = tmp_path / "s.kohakutr"
    seen = await _record(creature, path)
    if saved is not None:
        store = SessionStore(str(path))
        store.state["scribe:prompt_edits"] = saved
        store.close(update_status=False)
    llm = ScriptedLLM(["ok"])
    async with _resumed(path, llm) as agent:
        assert (await agent.run("again")).ok
        assert _system(llm) == seen
