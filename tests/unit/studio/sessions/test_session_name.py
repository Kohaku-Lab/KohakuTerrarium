"""Session display names persist into the session file (``meta["name"]``)."""

from types import SimpleNamespace

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.studio.persistence.resume import resume_session
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.terrarium.creature.host import Creature
from tests.helpers.two_workers import team_of_two, two_workers


def _recipe(tmp_path, creature_dir):
    recipe = tmp_path / "pair.yaml"
    rel = creature_dir.resolve().as_posix()
    recipe.write_text(
        "terrarium:\n  name: pair\n  creatures:\n"
        f"    - {{ name: gamma, base_config: '{rel}' }}\n"
        f"    - {{ name: delta, base_config: '{rel}' }}\n",
        encoding="utf-8",
    )
    return recipe


async def test_names_persist_on_create_and_rename_and_drive_resume(
    tmp_path, scripted, creature_dir, monkeypatch
):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    service = LocalTerrariumService(engine)
    try:
        unnamed = await lifecycle.start_creature(service, config_path=str(creature_dir))
        named = await lifecycle.start_creature(
            service, config_path=str(creature_dir), name="scout"
        )
        team = await lifecycle.start_terrarium(
            service, config_path=str(_recipe(tmp_path, creature_dir)), name=" Pair run "
        )
        recipe_named = await lifecycle.start_terrarium(
            service, config_path=str(_recipe(tmp_path, creature_dir))
        )
        stores = engine._session_stores
        assert stores[unnamed.session_id].meta.get("name") is None
        assert stores[named.session_id].meta.get("name") == "scout"
        assert stores[team.session_id].meta.get("name") == "Pair run"
        assert stores[recipe_named.session_id].meta.get("name") is None

        await lifecycle.rename_session(service, team.session_id, "Pair night run")
        assert stores[team.session_id].meta.get("name") == "Pair night run"
        await lifecycle.rename_creature(
            service, unnamed.creatures[0]["creature_id"], "renamed-probe"
        )
        assert stores[unnamed.session_id].meta.get("name") == "renamed-probe"
        member = team.creatures[0]["creature_id"]
        await lifecycle.rename_creature(service, member, "gamma-2")
        assert stores[team.session_id].meta.get("name") == "Pair night run"
        team_path = stores[team.session_id].path
    finally:
        await engine.shutdown()

    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    service = LocalTerrariumService(engine)
    try:
        resumed = await resume_session(service, team_path)
        assert meta_for(service)[resumed.session_id]["name"] == "Pair night run"
    finally:
        await engine.shutdown()


def _dialogue(engine, creature_id):
    conversation = engine.get_creature(creature_id).agent.controller.conversation
    return [m["content"] for m in conversation.to_messages() if m["role"] == "user"]


async def test_a_renamed_creature_resumes_with_its_whole_history(
    tmp_path, scripted, creature_dir, monkeypatch
):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    service = LocalTerrariumService(engine)
    session = await lifecycle.start_creature(service, config_path=str(creature_dir))
    cid = session.creatures[0]["creature_id"]
    key = engine.get_creature(cid).name
    path = engine._session_stores[session.session_id].path
    await engine.get_creature(cid).agent.run("before the rename")
    await lifecycle.rename_creature(service, cid, "gamma")
    await engine.get_creature(cid).agent.run("after the rename")
    await engine.shutdown()

    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    try:
        resumed = await resume_session(LocalTerrariumService(engine), path)
        assert resumed.creatures[0]["name"] == "gamma"
        assert _dialogue(engine, cid) == ["before the rename", "after the rename"]
        assert engine._session_stores[resumed.session_id].load_meta()["agents"] == [key]
    finally:
        await engine.shutdown()


async def test_sessions_recorded_under_one_name_merge_without_mixing(
    tmp_path, scripted, creature_dir, monkeypatch
):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    service = LocalTerrariumService(engine)
    ids = []
    for text in ("said by the first", "said by the second"):
        session = await lifecycle.start_creature(service, config_path=str(creature_dir))
        ids.append(session.creatures[0]["creature_id"])
        await engine.get_creature(ids[-1]).agent.run(text)
    first, second = ids
    await lifecycle.rename_creature(service, first, "renamed")
    await engine.connect(first, second, channel="link")
    for cid in ids:
        await engine.get_creature(cid).agent.run(f"merged {cid}")
    said = {
        first: ["said by the first", f"merged {first}"],
        second: ["said by the second", f"merged {second}"],
    }
    keys = {cid: engine.get_creature(cid).agent.config.name for cid in ids}
    assert len(set(keys.values())) == 2
    store = engine._session_stores[engine.get_creature(first).graph_id]
    for cid, key in keys.items():
        events = store.get_events(key)
        texts = [e["content"] for e in events if e["type"] == "user_message"]
        assert texts == said[cid]
    names = {cid: engine.get_creature(cid).name for cid in ids}
    path = store.path
    await engine.shutdown()

    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    try:
        await resume_session(LocalTerrariumService(engine), path)
        assert {cid: _dialogue(engine, cid) for cid in ids} == said
        assert {cid: engine.get_creature(cid).name for cid in ids} == names
    finally:
        await engine.shutdown()


def test_persist_session_name_tolerates_missing_and_read_only_stores():
    service = SimpleNamespace(engine=SimpleNamespace(_session_stores={}))
    lifecycle.persist_session_name(service, "nope", "x")
    readonly = SimpleNamespace(_readonly=True, meta={})
    service.engine._session_stores["g"] = readonly
    lifecycle.persist_session_name(service, "g", "x")
    assert readonly.meta == {}


async def test_a_session_that_is_being_brought_back_is_listed_by_its_name(
    tmp_path, scripted, creature_dir, monkeypatch
):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    service = LocalTerrariumService(engine)
    try:
        started = await lifecycle.start_creature(
            service, config_path=str(creature_dir), name="scout"
        )
        await lifecycle.rename_session(service, started.session_id, "Night run")
        path = engine._session_stores[started.session_id].path
    finally:
        await engine.shutdown()

    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    service = LocalTerrariumService(engine)
    service.set_runtime_graph_meta_lookup(lambda sid: meta_for(service).get(sid, {}))
    seen = []
    start = Creature.start

    async def looked_at(self):
        await start(self)
        seen.append(lifecycle.list_sessions(service)[0].name)
        seen.append(lifecycle.get_session(service, self.graph_id).name)
        graph = (await service.runtime_graph_snapshot())["graphs"][0]
        seen.append(graph["name"])

    monkeypatch.setattr(Creature, "start", looked_at)
    try:
        await resume_session(service, path)
    finally:
        await engine.shutdown()
    assert seen[:2] == ["Night run", "Night run"]
    assert not seen[2].startswith("graph_")


async def test_teammates_on_different_machines_keep_different_names(scripted):
    async with two_workers() as (service, engines, *_workers):
        a, b = await team_of_two(service, engines)
        c = await service.add_creature(AgentConfig(name="c"))
        alone = await service.add_creature(AgentConfig(name="d"))
        await service.connect(c.creature_id, b.creature_id, channel="more")

        async def rename(creature, name):
            return (await lifecycle.rename_creature(service, creature, name))["name"]

        assert await rename(a.creature_id, "b") == a.name == "b_2"
        assert await rename(c.creature_id, "b") == "b_3"
        assert await rename(alone.creature_id, "b") == "b"
        # Its own name is free for a creature, and so is one that nobody has now.
        assert await rename(a.creature_id, "b_2") == "b_2"
        assert await rename(a.creature_id, "e") == "e"
        assert await rename(c.creature_id, "b_2") == "b_2"
        # A machine that is away keeps its names.
        await service.leave()
        assert await rename(b.creature_id, "e") == b.name == "e_2"


async def test_the_name_of_a_team_and_those_of_its_creatures_are_apart(scripted):
    """Also when it has one creature on each machine."""
    async with two_workers() as (service, engines, *_workers):
        ids, sessions = {}, {}
        for name, place in (("a", {"on_node": "w1"}), ("c", {})):
            started = await lifecycle.start_creature(
                service, config=AgentConfig(name=name), **place
            )
            ids[name] = started.creatures[0]["creature_id"]
            sessions[name] = started.session_id

        def called(name):
            engine = engines["w1"] if name == "a" else service.engine
            return engine.get_creature(ids[name]).name

        await service.connect(ids["a"], ids["c"], channel="news")
        for name in ids:
            await lifecycle.rename_session(service, sessions[name], "Research")
            assert called(name) == name
            await lifecycle.rename_creature(service, ids[name], f"{name}2")
            assert called(name) == f"{name}2"
            assert lifecycle.get_session(service, sessions[name]).name == "Research"
        await service.disconnect(ids["a"], ids["c"], channel="news")
        for name in ids:
            await lifecycle.rename_session(service, sessions[name], f"{name}3")
            assert called(name) == f"{name}3"
