"""A resumed creature has the prompt of its current runtime and its skill toggles."""

import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.session.resume.async_flow import resume_agent_async
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.skills.registry import SCRATCHPAD_ENABLED_KEY
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.testing.llm import ScriptedLLM

KEEP = "Always answer in French."


def _install(name: str, folder: Path | None = None) -> Path:
    path = (folder or Path.home() / ".claude/skills") / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"---\nname: {name}\ndescription: {name} things\n---\nbody", encoding="utf-8"
    )
    return path


@pytest.fixture
def creature(tmp_path):
    for name in ("alpha", "beta"):
        _install(name)
    folder = tmp_path / "creature"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        "name: scribe\nsystem_prompt: You are the scribe.\ninput: {type: none}\n",
        encoding="utf-8",
    )
    return folder


@pytest.fixture
def path(tmp_path):
    return tmp_path / "s.kohakutr"


async def _record(creature, path, change=lambda agent: None, *, early=False) -> str:
    """Run one turn after ``change(agent)``; return the prompt the model saw."""
    store = SessionStore(path)
    store.init_meta("s1", "agent", str(creature), str(creature), ["scribe"])
    llm = ScriptedLLM(["ok"])
    agent = await Agent.build(creature, llm=llm, io="headless", pwd=str(creature))
    if early:
        change(agent)
    agent.attach_session_store(store)
    await agent.start()
    try:
        if not early:
            change(agent)
        assert (await agent.run("hello")).ok
        return llm.call_log[-1][0]["content"]
    finally:
        await agent.stop()
        store.close()


@asynccontextmanager
async def _resumed(path, llm=None, entry="alone"):
    """Resume the creature alone or into an engine, and yield it running."""
    llm = llm or ScriptedLLM(["ok"])
    if entry == "engine":
        async with Terrarium() as engine:
            graph = engine.get_graph(await engine.adopt_session(path, llm=llm))
            (creature_id,) = graph.creature_ids
            yield engine.get_creature(creature_id).agent
        return
    agent, store = await resume_agent_async(path, llm=llm)
    await agent.start()
    try:
        yield agent
    finally:
        await agent.stop()
        store.close()


async def _next_request(path, entry="alone") -> list[dict]:
    """What the model of the resumed creature gets; one system message leads it."""
    llm = ScriptedLLM(["ok"])
    async with _resumed(path, llm, entry) as agent:
        assert (await agent.run("again")).ok
    request = llm.call_log[-1]
    assert [m["role"] for m in request].count("system") == 1
    assert request[0]["role"] == "system"
    return request


def _toggles(agent) -> dict[str, bool]:
    return {skill.name: skill.enabled for skill in agent.skills.all()}


ENTRIES = pytest.mark.parametrize("entry", ["alone", "engine"])


@ENTRIES
async def test_the_prompt_lists_todays_skills_and_keeps_what_was_added(
    creature, path, entry
):
    seen = await _record(creature, path, lambda a: a.update_system_prompt(KEEP))
    assert "- `alpha`" in seen and seen.endswith(KEEP)
    if entry == "alone":
        assert (await _next_request(path))[0]["content"] == seen
    (Path.home() / ".claude/skills/alpha/SKILL.md").unlink()
    _install("gamma")
    for _ in range(2):
        llm = ScriptedLLM(["ok"])
        async with _resumed(path, llm, entry) as agent:
            assert (await agent.run("again")).ok
            prompt = agent.get_system_prompt()
        assert "- `alpha`" not in prompt
        assert "- `beta`" in prompt and "- `gamma`" in prompt
        assert "You are the scribe." in prompt and prompt.count(KEEP) == 1
        # The model reads it once, in the prompt or beside a message.
        assert "You are the scribe." in llm.call_log[-1][0]["content"]
        assert str(llm.call_log[-1]).count("- `gamma`") == 1


@pytest.mark.parametrize("early", [False, True], ids=["recorded", "before-attach"])
@ENTRIES
async def test_a_replaced_prompt_stays_replaced(creature, path, entry, early):
    def change(agent):
        agent.update_system_prompt("dropped by the replacement")
        agent.update_system_prompt("Only this.", replace=True)
        agent.update_system_prompt(KEEP)
        agent.skills.disable("alpha")

    await _record(creature, path, change, early=early)
    request = await _next_request(path, entry)
    assert request[0]["content"] == f"Only this.\n\n{KEEP}"


@ENTRIES
async def test_history_rebuilt_from_events_has_the_prompt(creature, path, entry):
    seen = await _record(creature, path)
    store = SessionStore(path)
    for table in (store.conversation, store.state):
        for key in list(table.keys()):
            name = key.decode() if isinstance(key, bytes) else key
            if table is store.conversation or "snapshot" in name:
                del table[key]
    store.close(update_status=False)
    system, *said = await _next_request(path, entry)
    assert "You are the scribe." in system["content"]
    assert "- `alpha`" in system["content"]
    assert entry == "engine" or system["content"] == seen
    assert [m["content"] for m in said] == ["hello", "ok", "again"]


@pytest.mark.parametrize("saved", ["{broken", "[1]", '{"replaced": 3}'])
async def test_unusable_prompt_edits_are_ignored(creature, path, saved):
    seen = await _record(creature, path)
    store = SessionStore(path)
    store.state["scribe:prompt_edits"] = saved
    store.close(update_status=False)
    assert (await _next_request(path))[0]["content"] == seen


async def test_skill_toggles_survive_every_resume(creature, path):
    def change(agent):
        agent.skills.disable("alpha")
        agent.skills.disable("beta")

    await _record(creature, path, change)
    (Path.home() / ".claude/skills/beta/SKILL.md").unlink()
    _install("gamma")
    async with _resumed(path) as agent:
        assert _toggles(agent) == {"alpha": False, "gamma": True}
    _install("beta")
    async with _resumed(path) as agent:
        assert _toggles(agent) == {"alpha": False, "beta": False, "gamma": True}
        agent.skills.enable("beta")
        saved = json.loads(agent.session.scratchpad.get(SCRATCHPAD_ENABLED_KEY))
        assert saved == {"alpha": False, "beta": True}
        assert (await agent.run("again")).ok
    async with _resumed(path) as agent:
        assert _toggles(agent) == {"alpha": False, "beta": True, "gamma": True}


@pytest.mark.parametrize(
    "payload", ["{not json", "[1, 2]", "[" * 200_000], ids=["broken", "list", "deep"]
)
async def test_unusable_toggles_are_ignored(creature, path, payload, caplog):
    seen = await _record(
        creature,
        path,
        lambda agent: agent.session.scratchpad.set(SCRATCHPAD_ENABLED_KEY, payload),
    )
    logging.getLogger("kohakuterrarium").addHandler(caplog.handler)
    try:
        async with _resumed(path) as agent:
            assert _toggles(agent) == {"alpha": True, "beta": True}
            assert agent.get_system_prompt() == seen
    finally:
        logging.getLogger("kohakuterrarium").removeHandler(caplog.handler)
    warned = [r for r in caplog.records if "skills-enabled" in r.getMessage()]
    assert len(warned) == 1


@pytest.mark.parametrize("listed_at_save", [False, True])
async def test_config_default_still_decides_untouched_skills(
    creature, path, monkeypatch, listed_at_save
):
    """A package skill follows the config's ``skills:`` until the user toggles it."""
    package = Path.home() / ".kohakuterrarium/packages/pack"
    _install("gamma", package / "skills")
    (package / "kohaku.yaml").write_text(
        "name: pack\nversion: 0.1.0\n"
        "skills:\n  - {name: gamma, path: skills/gamma}\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("KT_CONFIG_DIR", str(Path.home() / ".kohakuterrarium"))
    config = creature / "config.yaml"
    base = config.read_text(encoding="utf-8")

    def list_gamma(listed: bool) -> None:
        config.write_text(
            base + ("skills: [gamma]\n" if listed else ""), encoding="utf-8"
        )

    list_gamma(listed_at_save)
    await _record(creature, path, lambda agent: agent.skills.disable("alpha"))
    for listed in (listed_at_save, not listed_at_save):
        list_gamma(listed)
        async with _resumed(path) as agent:
            assert _toggles(agent) == {"alpha": False, "beta": True, "gamma": listed}
            if listed is not listed_at_save:
                agent.skills.enable("gamma")
                agent.skills.disable("gamma")
                assert (await agent.run("again")).ok

    list_gamma(True)
    async with _resumed(path) as agent:
        assert _toggles(agent) == {"alpha": False, "beta": True, "gamma": False}


@pytest.mark.parametrize("kind", ["agent", "recipe", "manifest"])
async def test_an_engine_restores_the_toggles_of_that_creature_only(
    creature, tmp_path, kind
):
    """Every engine path, adopting into an engine that already runs another graph."""
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    if kind == "agent":
        path = sessions / "s.kohakutr"
        await _record(creature, path, lambda agent: agent.skills.disable("alpha"))
    else:
        recipe = tmp_path / "terrarium.yaml"
        recipe.write_text(
            "terrarium:\n  name: solo\n  creatures:\n"
            f"    - {{name: scribe, base_config: '{creature.as_posix()}'}}\n",
            encoding="utf-8",
        )
        async with Terrarium(session_dir=str(sessions)) as engine:
            await engine.apply_recipe(
                str(recipe), llm=ScriptedLLM(["ok"]), pwd=str(tmp_path)
            )
            source = engine.get_creature("scribe").agent
            source.skills.disable("alpha")
            assert (await source.run("hello")).ok
        (path,) = sessions.glob("*.kohakutr")
        if kind == "recipe":
            store = SessionStore(path)
            store.meta[MANIFEST_KEY] = None
            store.close(update_status=False)

    async with Terrarium(pwd=str(tmp_path)) as engine:
        other = await engine.add_creature(
            creature, name="other", llm=ScriptedLLM(["ok"]), io="headless"
        )
        graph = engine.get_graph(
            await engine.adopt_session(path, llm=ScriptedLLM(["ok"]))
        )
        (creature_id,) = graph.creature_ids
        resumed = engine.get_creature(creature_id).agent
        assert _toggles(resumed) == {"alpha": False, "beta": True}
        assert _toggles(other.agent) == {"alpha": True, "beta": True}
        assert (await resumed.run("again")).ok
        # The engine rebuilds the whole prompt shortly after a creature starts.
        resumed.refresh_system_prompt()
        prompt = resumed.get_system_prompt()
        assert "- `beta`" in prompt and "- `alpha`" not in prompt
