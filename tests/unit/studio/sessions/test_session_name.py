"""What a session and its creatures are called, and that no name mixes two of them."""

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.terrarium.creature.host import Creature
from tests.helpers.machines.two_workers import team_of_two, two_workers


async def test_a_session_is_called_like_its_creature_until_it_has_a_name_of_its_own(
    tmp_path, scripted, creature_dir
):
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        service = LocalTerrariumService(engine)
        config = str(creature_dir)
        unnamed = await lifecycle.start_creature(service, config_path=config)
        named = await lifecycle.start_creature(
            service, config_path=config, name="scout"
        )

        def saved(session):
            return engine._session_stores[session.session_id].meta.get("name")

        async def rename(session, name):
            creature = session.creatures[0]["creature_id"]
            await lifecycle.rename_creature(service, creature, name)

        assert (saved(unnamed), saved(named)) == (None, "scout")
        await rename(unnamed, "probe-2")
        assert lifecycle.get_session(service, unnamed.session_id).name == "probe-2"
        assert saved(unnamed) is None
        await rename(named, "ranger")
        assert saved(named) == "ranger"

        await lifecycle.rename_session(service, named.session_id, "Night watch")
        creature = engine.get_creature(named.creatures[0]["creature_id"])
        assert creature.name == "ranger"
        await rename(named, "owl")
        assert (creature.name, saved(named)) == ("owl", "Night watch")


def _dialogue(engine, creature_id):
    conversation = engine.get_creature(creature_id).agent.controller.conversation
    return [m["content"] for m in conversation.to_messages() if m["role"] == "user"]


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
        # A list leaves it out while creatures of it are missing.
        assert lifecycle.list_sessions(service) == []
        seen.append(lifecycle.get_session(service, self.graph_id).name)
        graph = (await service.runtime_graph_snapshot())["graphs"][0]
        seen.append(graph["name"])

    monkeypatch.setattr(Creature, "start", looked_at)
    try:
        await resume_session(service, path)
        seen.insert(0, lifecycle.list_sessions(service)[0].name)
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

        assert await rename(a.creature_id, "b") == a.name == "b_w1"
        assert await rename(c.creature_id, "b") == "b_host"
        assert await rename(alone.creature_id, "b") == "b"
        # Its own name is free for a creature, and so is one that nobody has now.
        assert await rename(a.creature_id, "b_w1") == "b_w1"
        assert await rename(a.creature_id, "e") == "e"
        assert await rename(c.creature_id, "b_w1") == "b_w1"
        assert await rename(b.creature_id, "e_host") == "e_host"
        assert await rename(c.creature_id, "e") == "e_host_2"
        # A machine that is away keeps its names.
        await service.leave()
        assert await rename(b.creature_id, "e") == b.name == "e_w2"
