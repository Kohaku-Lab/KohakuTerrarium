"""Tests for the graph id a caller asks a resumed session to have."""

import pytest

from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.errors import SessionNotResumableError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.graph import manifest as graph_manifest
from kohakuterrarium.terrarium.resume import resume as resume_mod
from kohakuterrarium.testing.llm import ScriptedLLM


@pytest.fixture(params=["manifest", "agent", "recipe"])
async def saved(request, tmp_path):
    """One saved session, resumable only the way ``request.param`` names."""
    path = tmp_path / "saved.kohakutr"
    member = tmp_path / "scout"
    member.mkdir()
    (member / "config.yaml").write_text("name: scout\nsystem_prompt: x\n")
    recipe = tmp_path / "team.yaml"
    recipe.write_text(
        "terrarium:\n  name: team\n  creatures:\n"
        "    - name: scout\n      base_config: ./scout\n"
    )
    async with Terrarium() as engine:
        if request.param == "recipe":
            graph = await engine.apply_recipe(
                str(recipe), session=path, pwd=str(tmp_path), llm=ScriptedLLM(["ok"])
            )
            [creature] = engine.list_creatures()
            engine._session_stores[graph.graph_id].meta["config_path"] = str(recipe)
        else:
            creature = await engine.add_creature(
                AgentConfig(name="scout"),
                llm=ScriptedLLM(["ok"]),
                session=path,
                pwd=str(tmp_path),
                io="headless",
            )
        assert (await creature.run("before", timeout=30)).ok
    if request.param != "manifest":
        store = SessionStore(path)
        store.meta[graph_manifest.MANIFEST_KEY] = None
        if request.param == "recipe":
            store.meta["config_type"] = "terrarium"
        store.close(update_status=False)
    return path


async def _adopt(engine, path, **options):
    gid = await engine.adopt_session(path, llm=ScriptedLLM(["ok"]), **options)
    [creature] = [c for c in engine.list_creatures() if c.graph_id == gid]
    assert (await creature.run("after", timeout=30)).ok
    events = engine._session_stores[gid].get_events("scout")
    said = [e["content"] for e in events if e["type"] == "user_message"]
    assert said[0] == "before" and said[-1] == "after"
    return gid


async def test_the_requested_id_is_used_unless_a_live_graph_has_it(saved):
    async with Terrarium() as engine:
        assert await _adopt(engine, saved, graph_id="wanted") == "wanted"
        assert set(engine._environments) == set(engine._topology.graphs) == {"wanted"}
    async with Terrarium() as engine:
        await engine.add_creature(
            AgentConfig(name="other"), llm=ScriptedLLM(["ok"]), io="headless"
        )
        [taken] = engine._topology.graphs
        gid = await _adopt(engine, saved, graph_id=taken)
        assert gid != taken
        assert set(engine._topology.graphs) == {taken, gid}


async def test_a_failed_resume_leaves_no_graph_and_the_id_free(saved, monkeypatch):
    async with Terrarium() as engine:
        with monkeypatch.context() as scoped:

            async def refuse(*_args, **_kwargs):
                raise RuntimeError("no room")

            scoped.setattr(engine, "add_creature", refuse)
            scoped.setattr(engine, "apply_recipe", refuse)
            with pytest.raises(RuntimeError, match="no room"):
                await resume_mod.resume_into_engine(engine, saved, graph_id="wanted")
            # One folder for all or one for each, not both.
            with pytest.raises(ValueError, match="mutually exclusive"):
                await resume_mod.resume_into_engine(
                    engine, saved, pwd=".", workspace_overrides={"alice": "."}
                )
        assert not engine._topology.graphs and not engine._environments
        assert await _adopt(engine, saved, graph_id="wanted") == "wanted"


async def test_a_session_of_an_unknown_kind_is_not_resumed(tmp_path):
    path = tmp_path / "of-another-program.kohakutr"
    store = SessionStore(path)
    store.init_meta("x", "agent", "x", str(tmp_path), ["alice"])
    store.meta["config_type"] = "bogus"
    store.close(update_status=False)
    async with Terrarium() as engine:
        with pytest.raises(SessionNotResumableError, match="bogus"):
            await resume_mod.resume_into_engine(engine, path)
        assert not engine.list_graphs()


@pytest.mark.parametrize(
    "io, reads, prints",
    [(None, False, 1), ("headless", False, 0), ("config", True, 1)],
)
async def test_resume_takes_the_io_of_add_creature(
    saved, request, capsys, io, reads, prints
):
    # A recipe member never reads the terminal, as when the recipe is applied.
    reads = reads and "recipe" not in request.node.callspec.id
    options = {} if io is None else {"io": io}
    engine = await Terrarium.resume(saved, llm=ScriptedLLM(["back again"]), **options)
    async with engine:
        [creature] = engine.list_creatures()
        assert isinstance(creature.agent.input, NoneInput) is not reads
        assert (await creature.run("after", timeout=30)).ok
    assert capsys.readouterr().out.count("back again") == prints

    with pytest.raises(ValueError, match="io= must be"):
        await Terrarium.resume(saved, io="loud")
