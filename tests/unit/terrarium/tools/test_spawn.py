"""``group_add_node`` on a live engine: what the new creature gets from its creator.

The limits on spawning and the channels are tested in ``test_group_engine``.
"""

from contextlib import asynccontextmanager

import pytest

from kohakuterrarium.builtins.plugins.sandbox import roots
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.llm.presets.catalog import get_all_presets
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.tools.spawn.spawn import GroupAddNodeTool
from tests.helpers.waiting import wait_until
from tests.unit.terrarium.tools.team import call

PACKED = "@biome/creatures/kid"
MISSING = "missing/model"
MINE, OTHER, THIRD = [f"openai/{n}" for p, n in get_all_presets() if p == "openai"][:3]


def _write_kid(folder, llm=""):
    folder.mkdir(parents=True, exist_ok=True)
    named = f"llm: {llm}\n" if llm else ""
    (folder / "config.yaml").write_text(f"name: kid\nsystem_prompt: hi\n{named}")
    return str(folder)


@asynccontextmanager
async def _lead(folder, llm=MINE, **config):
    """An engine with one creature that works in ``folder``."""
    engine = Terrarium()
    try:
        lead = AgentConfig(name="lead", llm_profile=llm, **config)
        yield engine, await engine.add_creature(lead, pwd=str(folder), start=False)
    finally:
        await engine.shutdown()


async def test_a_child_runs_below_its_creator_and_gets_the_task(tmp_path):
    kid = _write_kid(tmp_path / "kid")
    async with _lead(tmp_path) as (engine, lead):
        channels = set(engine.get_graph(lead.graph_id).channels)
        # A call that names the config as before does the same.
        for named in ("config_path", "config_ref"):
            args = {named: kid, "name": named, "task": "do the thing"}
            made, error = await call(engine, lead, GroupAddNodeTool, **args)
            assert error is None and made["task_delivered"] is True
            child = engine.get_creature(made["creature_id"])
            assert child.graph_id == lead.graph_id
            assert child.parent_creature_id == lead.creature_id
            assert child.is_running and not child.is_privileged

            def heard():
                messages = child.agent.controller.conversation.get_messages()
                return any("do the thing" in str(one.content) for one in messages)

            await wait_until(heard, timeout=10)
        assert set(engine.get_graph(lead.graph_id).channels) == channels


# What the creator runs on, its table for children, what the config names and what the
# call asks for; then what the child runs on, who chose it, and what could not be used.
@pytest.mark.parametrize(
    ("table", "configured", "asked", "runs_on", "source", "instead_of"),
    [
        ({}, "", "", MINE, "caller", None),
        ({}, "parent", "", MINE, "caller", None),
        ({}, OTHER, "", OTHER, "config", None),
        ({"default": THIRD}, OTHER, MINE, MINE, "explicit", None),
        ({"default": OTHER}, "", "", OTHER, "child_default", None),
        ({"default": OTHER}, "parent", "", OTHER, "child_default", None),
        ({"default": OTHER}, "inherit", "", OTHER, "child_default", None),
        ({"default": OTHER}, "default", "", OTHER, "child_default", None),
        # A default for all does not replace the model of a config, its own entry does.
        ({"default": OTHER}, THIRD, "", THIRD, "config", None),
        ({PACKED: OTHER}, THIRD, "", OTHER, "child_models", None),
        ({PACKED: OTHER, "default": THIRD}, "", "", OTHER, "child_models", None),
        (
            {PACKED: OTHER, "default": THIRD},
            "child-default",
            "",
            OTHER,
            "child_models",
            None,
        ),
        ({"default": MISSING}, "", "", MINE, "caller", MISSING),
        ({"default": MISSING}, "child_default", "", MINE, "caller", MISSING),
    ],
)
async def test_the_model_of_a_child(
    tmp_path, monkeypatch, table, configured, asked, runs_on, source, instead_of
):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "kt"))
    package = tmp_path / "kt" / "packages" / "biome"
    _write_kid(package / "creatures" / "kid", configured)
    (package / "kohaku.yaml").write_text(
        "name: biome\nversion: '1'\ncreatures: [{name: kid, path: creatures/kid}]\n"
    )
    save_api_key("openai", "k")
    async with _lead(tmp_path, child_models=table) as (engine, lead):
        args = {"config_path": PACKED, **({"llm": asked} if asked else {})}
        made, error = await call(engine, lead, GroupAddNodeTool, **args)
        assert error is None
        child = engine.get_creature(made["creature_id"])
        assert child.agent.llm_identifier() == runs_on
        assert (made["llm_source"], made.get("llm_fallback_from")) == (
            source,
            instead_of,
        )


@pytest.mark.parametrize("table", [{}, {"default": MISSING}])
async def test_a_model_without_a_name_is_shared_with_the_child(tmp_path, table):
    kid = _write_kid(tmp_path / "kid", "child-default")
    async with _lead(tmp_path, llm="", child_models=table) as (engine, lead):
        made, error = await call(engine, lead, GroupAddNodeTool, config_path=kid)
        assert error is None and made["llm_source"] == "caller"
        child = engine.get_creature(made["creature_id"])
        assert child.agent.llm is lead.agent.llm


async def test_a_child_works_where_the_sandbox_of_its_creator_lets_it(
    tmp_path, monkeypatch
):
    # The folder of the test is among the temporary ones, which a sandbox lets through.
    monkeypatch.setattr(roots, "temp_roots", lambda: [])
    here = tmp_path.resolve()
    kid, home = _write_kid(here / "kid"), here / "lead"
    (home / "part").mkdir(parents=True)
    (here / "other").mkdir()
    sandbox = [{"name": "sandbox"}]
    async with _lead(home, plugins=sandbox) as (engine, lead):
        # A sandbox knows the folder of its creature once that runs.
        await lead.start()
        _, error = await call(
            engine, lead, GroupAddNodeTool, config_path=kid, pwd="../other/./"
        )
        assert repr(str(here / "other")) in error and "sandbox: " in error
        assert engine.list_creatures() == [lead]
        made, error = await call(
            engine, lead, GroupAddNodeTool, config_path=kid, pwd="../lead/./part"
        )
        assert error is None
        child = engine.get_creature(made["creature_id"])
        assert child.build_pwd == str(home / "part")


async def test_a_child_that_cannot_take_the_policies_is_removed(tmp_path, monkeypatch):
    kid = _write_kid(tmp_path / "kid")

    async def fails(_child):
        raise KeyError("no 'sandbox' plugin")

    async with _lead(tmp_path) as (engine, lead):
        monkeypatch.setattr(engine, "settle", fails)
        _, error = await call(
            engine, lead, GroupAddNodeTool, config_path=kid, task="go"
        )
        assert "no 'sandbox' plugin" in error
        assert engine.list_creatures() == [lead]
