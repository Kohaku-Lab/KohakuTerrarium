"""Skill toggles saved in a session come back on every resume entry point."""

import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.session.resume.async_flow import resume_agent_async
from kohakuterrarium.session.resume.resume import resume_agent
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.skills.registry import SCRATCHPAD_ENABLED_KEY
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.testing.llm import ScriptedLLM

KEEP = "Always answer in French."


def _install(name: str, root: str = ".claude/skills") -> Path:
    path = Path.home() / root / name / "SKILL.md"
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


async def _record(creature, path, change=None) -> str:
    """Run one turn after ``change(agent)``; return the prompt the model last saw."""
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
    agent.attach_session_store(store)
    await agent.start()
    try:
        if change is not None:
            change(agent)
        assert (await agent.run("hello")).ok
        return llm.call_log[-1][0]["content"]
    finally:
        await agent.stop()
        store.close()


@asynccontextmanager
async def _resumed(path, llm=None, *, sync=False):
    """Resume a standalone agent through the sync or async entry point."""
    llm = llm or ScriptedLLM(["ok"])
    if sync:
        agent, store = resume_agent(path, llm=llm)
    else:
        agent, store = await resume_agent_async(path, llm=llm)
    try:
        yield agent
    finally:
        await agent.stop()
        store.close()


def _toggles(agent) -> dict[str, bool]:
    return {skill.name: skill.enabled for skill in agent.skills.all()}


def _listed(prompt: str) -> set[str]:
    return {name for name in ("alpha", "beta", "gamma") if f"- `{name}`" in prompt}


@pytest.mark.parametrize("sync", [True, False])
async def test_disabled_skill_stays_off_and_later_toggles_keep_it_off(
    creature, tmp_path, sync
):
    path = tmp_path / "s.kohakutr"
    await _record(creature, path, lambda agent: agent.skills.disable("alpha"))

    async with _resumed(path, sync=sync) as agent:
        assert _toggles(agent) == {"alpha": False, "beta": True}
        await agent.start()
        assert (await agent.run("again")).ok
        assert _toggles(agent) == {"alpha": False, "beta": True}

        agent.skills.disable("beta")
        saved = json.loads(agent.session.scratchpad.get(SCRATCHPAD_ENABLED_KEY))
        assert saved == {"alpha": False, "beta": False}


async def test_session_without_toggles_keeps_its_prompt(creature, tmp_path):
    path = tmp_path / "s.kohakutr"
    seen = await _record(creature, path, lambda agent: agent.update_system_prompt(KEEP))
    _install("gamma")
    async with _resumed(path) as agent:
        assert agent.get_system_prompt() == seen
        assert SCRATCHPAD_ENABLED_KEY not in agent.session.scratchpad
        assert _toggles(agent) == {"alpha": True, "beta": True, "gamma": True}


async def test_disabling_and_reenabling_every_skill(creature, tmp_path):
    """Disabling and re-enabling every skill survives a resume."""
    path = tmp_path / "s.kohakutr"

    def change(agent):
        agent.skills.disable("alpha")
        agent.skills.disable("beta")

    await _record(creature, path, change)
    async with _resumed(path) as agent:
        assert _toggles(agent) == {"alpha": False, "beta": False}
        await agent.start()
        agent.skills.enable("beta")
        assert (await agent.run("again")).ok

    async with _resumed(path) as agent:
        assert _toggles(agent) == {"alpha": False, "beta": True}


async def test_replaced_prompt_is_kept(creature, tmp_path):
    path = tmp_path / "s.kohakutr"

    def change(agent):
        agent.update_system_prompt("Only this.", replace=True)
        agent.skills.disable("alpha")

    await _record(creature, path, change)
    async with _resumed(path) as agent:
        assert agent.get_system_prompt() == "Only this."
        assert _toggles(agent) == {"alpha": False, "beta": True}


async def test_skills_added_or_removed_after_the_save(creature, tmp_path):
    path = tmp_path / "s.kohakutr"
    await _record(creature, path, lambda agent: agent.skills.disable("alpha"))
    (Path.home() / ".claude/skills/beta/SKILL.md").unlink()
    _install("gamma")
    async with _resumed(path) as agent:
        assert _toggles(agent) == {"alpha": False, "gamma": True}


@pytest.mark.parametrize(
    "payload", ["{not json", "[1, 2]", "[" * 200_000], ids=["broken", "list", "deep"]
)
async def test_unusable_toggles_are_ignored(creature, tmp_path, payload, caplog):
    path = tmp_path / "s.kohakutr"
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
    creature, tmp_path, monkeypatch, listed_at_save
):
    """A package skill follows the config's ``skills:`` until the user toggles it."""
    package = Path.home() / ".kohakuterrarium/packages/pack"
    (package / "skills/gamma").mkdir(parents=True)
    (package / "skills/gamma/SKILL.md").write_text(
        "---\nname: gamma\ndescription: gamma things\n---\nbody", encoding="utf-8"
    )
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

    path = tmp_path / "s.kohakutr"
    list_gamma(listed_at_save)
    await _record(creature, path, lambda agent: agent.skills.disable("alpha"))
    for listed in (listed_at_save, not listed_at_save):
        list_gamma(listed)
        async with _resumed(path) as agent:
            assert _toggles(agent) == {"alpha": False, "beta": True, "gamma": listed}
            if listed is not listed_at_save:
                await agent.start()
                agent.skills.enable("gamma")
                agent.skills.disable("gamma")
                assert (await agent.run("again")).ok

    list_gamma(True)
    async with _resumed(path) as agent:
        assert _toggles(agent) == {"alpha": False, "beta": True, "gamma": False}


@pytest.mark.parametrize("kind", ["agent", "recipe", "manifest"])
async def test_engine_resume_restores_toggles(creature, tmp_path, kind):
    """Every engine path, adopting into an engine that already runs another graph."""
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    if kind == "agent":
        path = tmp_path / "s.kohakutr"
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
            store = SessionStore(str(path))
            store.meta[MANIFEST_KEY] = None
            store.close(update_status=False)

    async with Terrarium(pwd=str(tmp_path)) as engine:
        other = await engine.add_creature(
            creature, name="other", llm=ScriptedLLM(["ok"]), io="headless"
        )
        graph_id = await engine.adopt_session(path, llm=ScriptedLLM(["ok"]))
        (resumed,) = (
            c.agent for c in engine._creatures.values() if c.graph_id == graph_id
        )
        assert _toggles(resumed) == {"alpha": False, "beta": True}
        assert _toggles(other.agent) == {"alpha": True, "beta": True}
        assert (await resumed.run("again")).ok
        # The engine rebuilds the whole prompt shortly after a creature starts.
        resumed.refresh_system_prompt()
        assert _listed(resumed.get_system_prompt()) == {"beta"}
