"""Resuming a session whose creature or graph ids a live one has."""

import asyncio
from pathlib import Path

import pytest
from fastapi import HTTPException

from kohakuterrarium.api.routes.sessions_v2._helpers import resolve_creature_id
from kohakuterrarium.core.output_wiring import OutputWiringEntry
from kohakuterrarium.modules.trigger.timer import TimerTrigger
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.attach.session_creature import find_session_creature
from kohakuterrarium.studio.node.find import find_addressed, find_creature
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.creature.naming import record_key, rename_creature
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest, DriveQuery
from kohakuterrarium.terrarium.graph.identity import resolve_local_graph_target
from kohakuterrarium.terrarium.graph.manifest import load_manifest
from kohakuterrarium.terrarium.resume import manifest as manifest_resume
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.terrarium.session.unload import unload_session_graph

RECIPE = """
terrarium:
  name: team
  root:
    name: root
    system_prompt: lead
    output: {type: none}
  creatures:
    - name: coder
      system_prompt: x
      output: {type: none}
      output_wiring: [tester]
      channels: {listen: [news], can_send: [news]}
    - name: tester
      system_prompt: x
      output: {type: none}
      channels: {listen: [news]}
  channels:
    news: {description: n}
"""


@pytest.fixture
def recipe(tmp_path):
    path = tmp_path / "team.yaml"
    path.write_text(RECIPE)
    return str(path)


@pytest.fixture
async def engine(tmp_path):
    async with Terrarium(
        session_dir=str(tmp_path / "sessions"), pwd=str(tmp_path)
    ) as live:
        yield live


async def _start(engine, recipe):
    graph = await engine.apply_recipe(recipe)
    return graph.graph_id


async def _close(engine, graph_id):
    """End a team and keep its session; returns the saved file."""
    store = engine._session_stores[graph_id]
    await unload_session_graph(engine, graph_id)
    store.close(update_status=False)
    return store.path


def _members(engine, graph_id):
    """Members by record key."""
    creatures = [
        engine.get_creature(c) for c in engine.get_graph(graph_id).creature_ids
    ]
    return {record_key(creature): creature for creature in creatures}


def _ids(engine, graph_id):
    return {key: c.creature_id for key, c in _members(engine, graph_id).items()}


def _said(engine, graph_id, key):
    events = engine._session_stores[graph_id].get_events(key)
    return [e["content"] for e in events if e["type"] == "user_message"]


def _means(engine, graph_id, target):
    """The id that wiring, tools and messages of the graph reach by ``target``."""
    return resolve_local_graph_target(
        engine._topology,
        engine._creatures,
        caller_id=_ids(engine, graph_id)["root"],
        target=target,
    ).target_id


async def _drive(engine, graph_id, owner, assignee, scope):
    """A drive between two members, given by record key."""
    ids = _ids(engine, graph_id)
    actor = ActorRef("creature", ids[owner])
    return await engine._drive_runtime.manager_for(graph_id).create_drive(
        CreateDriveRequest(
            kind="generic",
            title="w",
            scope_type=scope,
            scope_id=ids[assignee] if scope == "creature" else graph_id,
            owner=actor,
            owner_scope=scope,
            created_by=actor,
            assignee_creature_id=ids[assignee],
        ),
        actor=actor,
        graph_id=graph_id,
        is_privileged=True,
    )


async def _settle_drives(engine, graph_id):
    for creature in _members(engine, graph_id).values():
        await engine._drive_runtime._reconcile_when_ready(creature)


async def test_a_saved_team_opens_beside_a_running_one_as_itself(engine, recipe):
    first = await _start(engine, recipe)
    assert (await _members(engine, first)["coder"].run("before", timeout=30)).ok
    path = await _close(engine, first)
    second = await _start(engine, recipe)
    assert _ids(engine, second)["coder"] == "coder"

    assert await engine.adopt_session(path) == first
    ids = _ids(engine, first)
    assert ids == {"root": "root_2", "coder": "coder_2", "tester": "tester_2"}
    members = _members(engine, first)
    assert {c.name for c in members.values()} == {"root", "coder", "tester"}
    assert members["coder"].agent.config.output_wiring[0].to == "tester"
    graph = engine.get_graph(first)
    assert set(graph.listen_edges) == set(ids.values())
    assert "news" in graph.listen_edges["coder_2"] & graph.send_edges["coder_2"]

    assert (await members["coder"].run("after", timeout=30)).ok
    assert _said(engine, first, "coder") == ["before", "after"]
    assert _said(engine, second, "coder") == []

    # A name, and the id of the earlier run, mean the session's own creature.
    service = LocalTerrariumService(engine)
    for graph_id, wanted in ((first, "coder_2"), (second, "coder")):
        assert find_creature(engine, graph_id, "coder").creature_id == wanted
        assert find_addressed(engine, graph_id, "coder").creature_id == wanted
        info = await find_session_creature(service, graph_id, "coder")
        assert info.creature_id == wanted
        assert _means(engine, graph_id, "coder") == wanted


async def test_a_creature_keeps_its_id_goes_back_to_an_earlier_one_or_gets_a_new_one(
    engine, recipe
):
    first = await _start(engine, recipe)
    path = await _close(engine, first)

    async def reopened():
        await engine.adopt_session(path)
        creature = _members(engine, first)["coder"]
        result = creature.creature_id, creature.former_ids
        await _close(engine, first)
        return result

    assert await reopened() == ("coder", ())
    second = await _start(engine, recipe)
    for _ in range(3):
        assert await reopened() == ("coder_2", ("coder",))
    # The first id is free again; the saved one is free too and stays.
    second_path = await _close(engine, second)
    assert await reopened() == ("coder_2", ("coder",))
    # Another creature has the saved id and the first one is free.
    third = await _start(engine, recipe)
    fourth = await _start(engine, recipe)
    assert _ids(engine, fourth)["coder"] == "coder_2"
    await _close(engine, third)
    assert await reopened() == ("coder", ("coder_2",))
    assert await reopened() == ("coder", ("coder_2",))
    # Both ids it ever had are taken.
    await engine.adopt_session(second_path)
    assert _ids(engine, second)["coder"] == "coder"
    assert await reopened() == ("coder_3", ("coder_2", "coder"))


async def test_an_earlier_id_means_the_creature_only_in_its_own_session(engine, recipe):
    first = await _start(engine, recipe)
    path = await _close(engine, first)
    second = await _start(engine, recipe)
    await engine.adopt_session(path)
    rename_creature(engine, _members(engine, first)["tester"], "Ada")
    for graph_id in (first, second):
        # Only the name the creature is shown as is left to find it by.
        for creature in _members(engine, graph_id).values():
            creature.former_names = []
            creature.config_name = ""
            creature.config.name = creature.agent.config.name = f"key-{creature.name}"

    service = LocalTerrariumService(engine)

    async def lookups(session_id, name):
        found = []
        try:
            found.append(find_creature(engine, session_id, name).creature_id)
        except KeyError:
            found.append(None)
        info = await find_session_creature(service, session_id, name)
        found.append(info.creature_id if info else None)
        try:
            found.append(
                await resolve_creature_id(
                    service, name, None if session_id == "_" else session_id
                )
            )
        except HTTPException as exc:
            assert exc.status_code == 404
            found.append(None)
        [answer] = set(found)
        return answer

    assert await lookups(first, "tester") == "tester_2"
    assert await lookups(second, "tester") == "tester"
    assert await lookups("_", "tester") == "tester"
    await _close(engine, second)
    assert await lookups(first, "tester") == "tester_2"
    assert await lookups("_", "tester") is None
    assert await lookups("elsewhere", "tester") is None


@pytest.mark.parametrize("newest_first", [False, True])
@pytest.mark.parametrize("plain", [False, True], ids=["numbered", "same ids"])
async def test_both_teams_come_back_after_a_restart_in_either_order(
    recipe, tmp_path, newest_first, plain
):
    """``plain``: both sessions were saved with the plain ids."""
    options = {"session_dir": str(tmp_path / "sessions"), "pwd": str(tmp_path)}
    drives = {}

    async def fill(engine, graph_id):
        members = _members(engine, graph_id)
        members["tester"].parent_creature_id = members["coder"].creature_id
        members["root"].agent.config.output_wiring = [
            OutputWiringEntry(to=members["tester"].creature_id)
        ]
        assert (await members["coder"].run(f"for {graph_id}", timeout=30)).ok
        assigned = await _drive(engine, graph_id, "root", "tester", "graph")
        drives[graph_id] = assigned.drive_id

    async with Terrarium(**options) as engine:
        first = await _start(engine, recipe)
        await fill(engine, first)
        path = await _close(engine, first)
        second = await _start(engine, recipe)
        await fill(engine, second)
        if not plain:
            await engine.adopt_session(path)
        paths = {first: path, second: engine._session_stores[second].path}

    order = [second, first] if newest_first else [first, second]
    async with Terrarium(**options) as engine:
        for graph_id in order:
            assert await engine.adopt_session(paths[graph_id]) == graph_id
        numbered = order[1] if plain else first
        for graph_id in order:
            suffix = "_2" if graph_id == numbered else ""
            ids = _ids(engine, graph_id)
            assert ids == {key: key + suffix for key in ("root", "coder", "tester")}
            members = _members(engine, graph_id)
            assert members["tester"].parent_creature_id == ids["coder"]
            [wired] = members["root"].agent.config.output_wiring
            assert _means(engine, graph_id, wired.to) == ids["tester"]
            graph = engine.get_graph(graph_id)
            assert set(graph.listen_edges) == set(graph.send_edges) == set(ids.values())
            await _settle_drives(engine, graph_id)
            manager = engine._drive_runtime.manager_for(graph_id)
            [record] = await manager.list_drives(DriveQuery(include_terminal=True))
            assignment = await manager.get_assignment(record.drive_id)
            assert record.drive_id == drives[graph_id]
            assert record.owner.identity == ids["root"]
            assert assignment.assignee_creature_id == ids["tester"]
            assert (await members["coder"].run("again", timeout=30)).ok
        for graph_id in order:
            assert _said(engine, graph_id, "coder") == [f"for {graph_id}", "again"]


async def test_two_saved_teams_open_together(engine, recipe, tmp_path):
    paths = []
    for _ in range(2):
        paths.append(await _close(engine, await _start(engine, recipe)))
    graphs = await asyncio.gather(*(engine.adopt_session(path) for path in paths))
    taken = [cid for gid in graphs for cid in _ids(engine, gid).values()]
    assert len(set(graphs)) == 2 and len(set(taken)) == 6
    for gid in graphs:
        assert (await _members(engine, gid)["coder"].run("hi", timeout=30)).ok
        assert _said(engine, gid, "coder") == ["hi"]


async def test_a_fork_opens_beside_its_source(engine, recipe, tmp_path):
    source = await _start(engine, recipe)
    assert (await _members(engine, source)["coder"].run("shared", timeout=30)).ok
    store = engine._session_stores[source]
    last = max(e["event_id"] for e in store.get_events("coder"))
    paths = []
    for name in ("one", "two"):
        child = store.fork(str(tmp_path / f"{name}.kohakutr"), at_event_id=last)
        paths.append(child.path)
        child.close(update_status=False)
    forks = await asyncio.gather(*(engine.adopt_session(path) for path in paths))
    assert len({source, *forks}) == 3
    for gid in forks:
        assert load_manifest(engine._session_stores[gid]).graph_id == gid
        assert (await _members(engine, gid)["coder"].run(gid, timeout=30)).ok
        assert _said(engine, gid, "coder") == ["shared", gid]
    assert _said(engine, source, "coder") == ["shared"]


async def test_wiring_by_id_and_parents_follow_and_a_renamed_creature_is_found(
    engine, recipe
):
    first = await _start(engine, recipe)
    members = _members(engine, first)
    members["tester"].parent_creature_id = "coder"
    rename_creature(engine, members["coder"], "Ada")
    # "coder" is now what the tester is called, and the id of "Ada".
    rename_creature(engine, members["tester"], "coder")
    members["root"].agent.config.output_wiring = [
        OutputWiringEntry(to="coder"),
        OutputWiringEntry(to="Ada"),
    ]
    path = await _close(engine, first)
    await _start(engine, recipe)
    await engine.adopt_session(path)
    members = _members(engine, first)
    assert members["tester"].parent_creature_id == "coder_2"
    wiring = members["root"].agent.config.output_wiring
    assert [entry.to for entry in wiring] == ["coder_2", "Ada"]
    assert find_creature(engine, first, "Ada").creature_id == "coder_2"
    assert find_creature(engine, first, "coder").creature_id == "tester_2"


async def test_drives_stay_with_their_owner_and_assignee(engine, recipe):
    first = await _start(engine, recipe)
    timer = TimerTrigger(interval=5000, prompt="look")
    await _members(engine, first)["coder"].agent.add_trigger(timer, "later")
    own = await _drive(engine, first, "coder", "coder", "creature")
    given = await _drive(engine, first, "root", "tester", "graph")
    path = await _close(engine, first)
    ids = {"root": "root", "coder": "coder", "tester": "tester"}
    # A further team takes the numbered ids too before the second resume.
    for number in (2, 3):
        await _start(engine, recipe)
        await engine.adopt_session(path)
        assert _ids(engine, first) == {k: f"{k}_{number}" for k in ids}
        manager = engine._drive_runtime.manager_for(first)
        await _settle_drives(engine, first)
        for drive_id, owner, assignee in (
            (own.drive_id, "coder", "coder"),
            (given.drive_id, "root", "tester"),
        ):
            record = await manager.get_drive(drive_id)
            assignment = await manager.get_assignment(drive_id)
            assert record.owner == ActorRef("creature", f"{owner}_{number}")
            assert assignment.assignee_creature_id == f"{assignee}_{number}"
            assert record.status.value == "active"
        assert (await manager.get_drive(own.drive_id)).scope_id == f"coder_{number}"
        await _close(engine, first)

    # The graph alone gets another id when another session has its name; once.
    copy = Path(path).with_name("copy.kohakutr")
    for ending in ("", ".drives"):
        Path(f"{path}{ending}").rename(f"{copy}{ending}")
    store = SessionStore(path)
    store.init_meta(first, "agent", "x", ".", ["somebody"])
    store.close(update_status=False)
    second = await engine.adopt_session(copy)
    assert second != first
    for _ in range(2):
        assert _ids(engine, second) == {k: f"{k}_3" for k in ids}
        await _settle_drives(engine, second)
        manager = engine._drive_runtime.manager_for(second)
        here = await manager.list_drives(DriveQuery(graph_id=second))
        assert {one.drive_id for one in here} == {own.drive_id, given.drive_id}
        assert (await manager.get_drive(given.drive_id)).scope_id == second
        for one in here:
            assignment = await manager.get_assignment(one.drive_id)
            assert assignment.assignee_graph_id == second
        triggers = _members(engine, second)["coder"].agent.trigger_manager.list()
        assert "later" in [one.trigger_id for one in triggers]
        await _close(engine, second)
        assert await engine.adopt_session(copy) == second


async def test_a_resume_that_fails_leaves_the_saved_ids(engine, recipe, monkeypatch):
    first = await _start(engine, recipe)
    path = await _close(engine, first)
    second = await _start(engine, recipe)

    async def refuse(*_args):
        raise RuntimeError("disk full")

    with monkeypatch.context() as scoped:
        scoped.setattr(manifest_resume._checkpoint, "checkpoint", refuse)
        with pytest.raises(RuntimeError, match="disk full"):
            await engine.adopt_session(path)
    assert [g.graph_id for g in engine.list_graphs()] == [second]
    store = SessionStore.open_readonly(path)
    assert {c.creature_id for c in load_manifest(store).creatures} == {
        "root",
        "coder",
        "tester",
    }
    store.close(update_status=False)
    assert engine._recipe_identities._reserved == set()
