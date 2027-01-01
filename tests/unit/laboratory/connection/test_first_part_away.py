"""A team keeps its id and name while the machine of the part it is called after is away."""

import asyncio
import threading
import time
from itertools import count
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.api.node import take_in
from kohakuterrarium.api.routes.persistence.resume.absent import bring_back
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session.machines.holder import TEAM_KEY
from kohakuterrarium.session.readonly.conversation import said_with
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.persistence.session_index import late_talk, reconcile
from kohakuterrarium.studio.sessions import lifecycle, rooms
from kohakuterrarium.terrarium.graph import topology
from kohakuterrarium.terrarium.multi_node.record import record_of
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(90)


async def _creature(one, name, node):
    made = await lifecycle.start_creature(
        one.service, config=AgentConfig(name=name), on_node=node
    )
    return made.session_id, made.creatures[0]["creature_id"]


async def _seen(one, session_id):
    """What the pages show of the only session: its ids, names, titles, who is there."""
    [row] = (await one.http.get("/sessions/open")).json()
    [listed] = (await one.http.get("/sessions/active")).json()
    [graph] = (await one.service.runtime_graph_snapshot())["graphs"]
    opened = (await one.http.get(f"/sessions/active/{session_id}")).json()
    return {
        "ids": {
            row["runtime_id"],
            listed["session_id"],
            graph["graph_id"],
            opened["session_id"],
        },
        "names": {row["title"], listed["name"], graph["name"], opened["name"]},
        "conversation": row["conversation_id"],
        "creatures": {one["name"] for one in opened["creatures"]},
        "channels": [channel["name"] for channel in opened["channels"]],
    }


@pytest.mark.parametrize("again", ["nobody", "the host", "both"])
async def test_the_team_is_the_same_session_all_the_time(tmp_path, monkeypatch, again):
    """Fault: the team was another session, with another name and link, until the machine
    of its first part was back; or it was in no list. ``again`` starts anew meanwhile.
    """
    ids = count(1)
    monkeypatch.setattr(
        topology, "uuid4", lambda: SimpleNamespace(hex=f"{next(ids):012x}")
    )
    async with host_and_worker(tmp_path, monkeypatch) as one:
        team, far = await _creature(one, "far", "w1")
        here, near = await _creature(one, "near", "_host")
        assert team < here
        for ends in ((near, far), (far, near)):
            await one.service.connect(*ends, channel="quay")
        await lifecycle.rename_session(one.service, team, "Harbour")
        sent = await one.service.send_channel_message(team, "quay", "Red sails")
        saved = Path(one.node.engine.get_creature(near).agent.session_store.path)
        copy = one.service.mirror.path_of(team)
        await wait_until(copy.exists, what="the copy")
        both = [
            one.node.engine.get_creature(near).agent.session_store,
            one.engine.get_creature(far).agent.session_store,
        ]
        await wait_until(
            lambda: all(store.get_channel_messages("quay") for store in both),
            what="the message on both",
        )
        await one.service.saved_teams.settled()
        before = await _seen(one, team)
        assert before == {
            "ids": {team},
            "names": {"Harbour"},
            "conversation": before["conversation"],
            "creatures": {"far", "near"},
            "channels": ["quay"],
        }

        await one.leave()
        if again != "nobody":
            await one.restart_host()
            await resume_session(one.service, saved, restore_runs=False)
            await bring_back(one.service, saved)
        assert await _seen(one, team) == before
        assert record_of(one.service).going_on(one.service) == {team}
        # It is named, spoken to and decided in under its id.
        await lifecycle.rename_session(one.service, team, "Pier")
        await one.service.send_channel_message(team, "quay", "Blue sails")
        await rooms.decide(one.service, team, "quay", sent.message_id, True)
        assert (await _seen(one, team))["names"] == {"Pier"}

        if again == "both":
            await one.restart_worker()
            await take_in(one.service, "w1")
        else:
            await one.come_back()

        await wait_until(
            lambda: far in one.engine
            and one.engine.get_creature(far).agent.session_store is not None,
            what="the first part",
        )
        there = one.engine.get_creature(far).agent.session_store
        await wait_until(
            lambda: not record_of(one.service).going_on(one.service)
            and there.load_meta()["name"] == "Pier"
            and lifecycle.get_session(one.service, team).name == "Pier",
            what="its new name",
        )
        assert await _seen(one, team) == {**before, "names": {"Pier"}}
        await wait_until(
            lambda: [m["text"] for m in there.room_decisions("quay")] == ["Red sails"],
            what="the decision",
        )

        # Away again, it is stopped as a whole from its one row.
        await one.leave()
        at = f"/sessions/open/{before['conversation']}/end"
        ended = (await one.http.post(at)).json()
        assert [waits["machine"] for waits in ended["waiting"]] == ["w1"]
        assert (await one.http.get("/sessions/active")).json() == []
        await one.come_back()
        await wait_until(lambda: not one.engine.list_creatures(), what="the end")


async def _in_each_list(one):
    """What each of the two lists calls the only session: its title, what it is about, what was said
    first in it, and the name it has without any of these."""
    [row] = (await one.http.get("/sessions/open")).json()
    asked = {"refresh": "true"}
    [saved] = (await one.http.get("/sessions", params=asked)).json()["sessions"]
    said = [
        (each["title"], each["summary"] or each["preview"], name)
        for each, name in ((row, row["config_name"]), (saved, saved["kt_name"]))
    ]
    # With a title or words the last one is not shown.
    return [one[:2] if any(one[:2]) else one for one in said]


async def _called(one):
    """What both lists call it."""
    said = await _in_each_list(one)
    assert said[0] == said[1], said
    return said[0]


@pytest.mark.parametrize("first", ["far", "near"])
async def test_a_team_nobody_named_is_called_by_what_was_said(
    tmp_path, monkeypatch, first
):
    """Fault: a team was called like one of its creatures, or that as soon as a machine
    was away. ``first`` is the one whose session the team is. The words of a turn that is
    over are there although the computer was slow to read the file before."""
    slow = {**vars(time), "thread_time": count(0, 10).__next__}
    monkeypatch.setattr(reconcile, "time", SimpleNamespace(**slow))
    ids = count(1)
    monkeypatch.setattr(
        topology, "uuid4", lambda: SimpleNamespace(hex=f"{next(ids):012x}")
    )
    async with host_and_worker(tmp_path, monkeypatch) as one:
        on = {"far": "w1", "near": "_host"}
        made = {
            name: await _creature(one, name, on[name])
            for name in sorted(on, key=lambda name: name != first)
        }
        team = made[first][0]
        ends = made["near"][1], made["far"][1]
        await one.service.connect(*ends, channel="quay", into=ends[1])
        await wait_until(one.service.mirror.path_of(made["far"][0]).exists)
        await one.service.saved_teams.settled()

        async def called_so(expected):
            """Each list hears of new words by itself, one a moment before the other."""
            said = []
            try:
                async with asyncio.timeout(10):
                    while (said := await _in_each_list(one)) != [expected, expected]:
                        await asyncio.sleep(0.05)
            except TimeoutError:
                pytest.fail(f"{said} instead of {expected}")

        # Nobody has spoken to it: only then it has the name of a creature.
        await called_so(("", "", "far"))
        await one.leave()
        assert await _called(one) == ("", "", "far")
        await one.come_back()
        await wait_until(lambda: not one.service._record.joining)
        for engine, words in ((one.engine, "Red sails"), (one.node.engine, "Blue")):
            [creature] = engine.list_creatures()
            assert (await creature.run(words, timeout=30)).ok
            await called_so(("", words))
        await one.leave()
        assert await _called(one) == ("", "Blue")
        await one.come_back()
        await wait_until(lambda: not one.service._record.joining)
        assert await _called(one) == ("", "Blue")
        # A name of a person goes before all of it, on each machine and in each list.
        await one.leave()
        await lifecycle.rename_session(one.service, team, "Pier")
        await called_so(("Pier", "Blue"))


async def test_a_team_that_grew_here_is_one_after_a_restart_without_its_machine(
    tmp_path, monkeypatch
):
    """Fault: when a session of this computer joined, the other machine's part went on
    naming the team by a former file. After a restart it had left the team."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        far_session, far = await _creature(one, "far", "w1")
        _, lead = await _creature(one, "lead", "_host")
        await one.service.connect(lead, far, channel="quay")
        copy = one.service.mirror.path_of(far_session)

        def names(file):
            """The sessions a file names as its team."""
            team = read_session_meta(file).get(TEAM_KEY) if file.exists() else ()
            return {member["sid"] for member in team or ()}

        await wait_until(lambda: len(names(copy)) == 2, what="the team")
        _, near = await _creature(one, "near", "_host")
        await one.service.connect(lead, near, channel="quay")
        saved = Path(one.node.engine.get_creature(lead).agent.session_store.path)
        await wait_until(
            lambda: saved.stem in names(copy),
            what="the new name of the team",
        )
        assert names(copy) == names(saved) == {saved.stem, far_session}

        await one.leave()
        await one.restart_host()
        await resume_session(one.service, saved, restore_runs=False)
        await bring_back(one.service, saved)
        [row] = (await one.http.get("/sessions/open")).json()
        assert {each["name"] for each in row["creatures"]} == {"lead", "near"}
        assert row["parts_away"] == ["w1"]


async def test_a_list_does_not_wait_for_the_record_of_another_machine(
    tmp_path, monkeypatch
):
    """Fault: each look at a list read all that a session over there had recorded, and a
    long one held the list up. The words come later, the last ones of a turn at once.
    """
    reads, go_on = [], threading.Event()
    go_on.set()

    def read(store, agent):
        reads.append(agent)
        assert go_on.wait(30)
        return said_with(store, agent)

    monkeypatch.setattr(reconcile, "said_with", read)
    # Whoever may rest does so for the whole test.
    monkeypatch.setattr(late_talk, "REST", 1_000_000)
    async with host_and_worker(tmp_path, monkeypatch) as one:
        session, _ = await _creature(one, "far", "w1")

        async def shown(**expected):
            """The row, once it has what is ``expected``."""
            async with asyncio.timeout(30):
                while True:
                    asked = {"refresh": "true"}
                    answer = await one.http.get("/sessions", params=asked)
                    [row] = answer.json()["sessions"] or [{}]
                    if expected.items() <= row.items():
                        return row
                    await asyncio.sleep(0.05)

        ended, tell = [], one.node.mirror.on_event

        def told(session_id, event_type):
            tell(session_id, event_type)
            if event_type in late_talk.TURN_OVER:
                ended.append(event_type)

        one.node.mirror.on_event = told

        async def hears(words):
            """A turn that is over here too: its end has the copy read once more."""
            [creature] = one.engine.list_creatures()
            before = len(ended)
            assert (await creature.run(words, timeout=30)).ok
            await wait_until(lambda: len(ended) > before, what="the end of the turn")

        await hears("Red sails")
        await shown(last_user="Red sails")

        go_on.clear()
        before = len(reads)
        await hears("Blue")
        await lifecycle.rename_session(one.service, session, "Pier")
        assert (await shown(title="Pier"))["last_user"] == "Red sails"
        await wait_until(lambda: len(reads) > before, what="the reading")
        assert (await shown(title="Pier"))["last_user"] == "Red sails"
        go_on.set()
        await shown(last_user="Blue")

        before = len(reads)
        for title in ("Quay", "Shed"):
            await lifecycle.rename_session(one.service, session, title)
            await shown(title=title, last_user="Blue")
        assert len(reads) == before
        await hears("White")
        await shown(last_user="White")
