"""Integration tests for a user who does not wait until a session has started.

Its creature takes long to start, as one whose server of tools does not answer. All goes
over HTTP as the page does it, with the creatures in this process, in their own and on
another machine.
"""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor, wait
from weakref import WeakValueDictionary

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.machines.answers.terrarium.session import (
    TerrariumSessionAdapter,
)
from kohakuterrarium.session import run_state
from kohakuterrarium.studio.persistence.recently_deleted import days
from kohakuterrarium.studio.persistence.resume import one_at_a_time as one_resume
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.terrarium.multi_node.record import record_of
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.machines.slow_start import SlowCreature
from tests.helpers.waiting import wait_until, wait_until_sync

pytestmark = pytest.mark.timeout(120)

DELETED = (409, "deleted")


@pytest.fixture(params=["same", "separate"])
def server(request, tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    monkeypatch.setenv("KT_NODE_PROCESS", request.param)
    script = tmp_path / "script.json"
    script.write_text(json.dumps({"script": ["fine"]}), encoding="utf-8")
    monkeypatch.setenv("KT_TEST_LLM_SCRIPT", str(script))
    monkeypatch.chdir(tmp_path)
    set_service(None)
    yield lambda: TestClient(create_app())
    set_service(None)
    close_session_index()


def test_delete_ends_a_start(server, tmp_path):
    """a first start → a session that is opened again → the session of a Gems → a Gems
    in its first start → a Gems whose session is running → one that comes back."""
    snail = SlowCreature(tmp_path / "snail", "snail")
    others = ThreadPoolExecutor()

    def saved() -> list[str]:
        found = client.get("/api/sessions", params={"refresh": True}).json()
        return [row["name"] for row in found["sessions"]]

    def halfway(work):
        """``work``, once the creature that it starts is halfway."""
        going = others.submit(work)
        wait_until_sync(snail.is_halfway, what="the start of the creature")
        return going

    def start():
        body = {"config_path": str(snail.folder), "pwd": str(tmp_path)}
        return client.post("/api/sessions/active/creature", json=body)

    def delete(what: str) -> None:
        gone = client.delete(f"/api/{what}")
        assert gone.status_code == 200, gone.text

    def nothing_is_left() -> bool:
        files = [*(tmp_path / "sessions").glob("*.kohakutr")]
        return (files, saved(), client.get("/api/sessions/active").json()) == (
            [],
            [],
            [],
        )

    def told(answer) -> tuple[int, str]:
        said = answer.result(30)
        return said.status_code, "deleted" if "was deleted" in said.text else said.text

    def gem(name: str) -> None:
        made = client.post(
            "/api/gems", json={"name": name, "creature": str(snail.folder)}
        )
        assert made.status_code == 200, made.text

    with others, server() as client:
        starting = halfway(start)
        (name,) = saved()
        delete(f"sessions/{name}")
        assert told(starting) == DELETED and nothing_is_left()

        snail.let_go()
        session = start().json()["session_id"]
        (name,) = saved()
        delete(f"sessions/active/{session}")
        snail.hold()
        coming = halfway(lambda: client.post(f"/api/sessions/{name}/resume"))
        delete(f"sessions/{name}")
        assert told(coming) == DELETED and nothing_is_left()

        snail.hold()
        halfway(lambda: gem("Ruby"))
        (name,) = saved()
        delete(f"sessions/{name}")
        assert nothing_is_left()
        delete("gems/ruby")

        snail.hold()
        halfway(lambda: gem("Beryl"))
        delete("gems/beryl")
        assert nothing_is_left() and client.get("/api/gems").json() == []

        snail.let_go()
        gem("Opal")
        assert client.post("/api/gems/opal/open").status_code == 200
        (name,) = saved()
        delete(f"sessions/{name}")
        assert nothing_is_left()
        assert client.post("/api/gems/opal/open").status_code == 200
        (name,) = saved()

    others = ThreadPoolExecutor()
    snail.hold()
    with others, server() as client:
        halfway(lambda: client.post("/api/gems/opal/open"))
        delete("gems/opal")
        # Its session stays, and is one of the user's like every other.
        assert saved() == [name] and client.get("/api/sessions/active").json() == []
        delete(f"sessions/{name}")
        assert nothing_is_left()


def next_program(monkeypatch, name: str) -> None:
    """What this process knows is gone, as after KT was closed."""
    monkeypatch.setattr(run_state, "BOOT_ID", name)
    monkeypatch.setattr(one_resume, "_files", WeakValueDictionary())


def test_what_is_wanted_of_a_start_happens_at_once(server, tmp_path, monkeypatch):
    """stop of a first start → a new name → the same for one that is opened again → end
    → one that comes back is listed with its creature, and asked for waits → a creature that is just joining goes → a team → one that comes back after a
    restart of KT is ended, and stays so."""
    snail = SlowCreature(tmp_path / "snail", "snail")
    hare = SlowCreature(tmp_path / "hare", "hare")
    hare.let_go()
    recipe = tmp_path / "terrarium.yaml"
    recipe.write_text(
        "terrarium:\n  name: race\n  creatures:\n"
        f"    - {{name: hare, base_config: '{hare.folder.as_posix()}'}}\n"
        f"    - {{name: snail, base_config: '{snail.folder.as_posix()}'}}\n",
        encoding="utf-8",
    )
    others = ThreadPoolExecutor()

    def ask(method: str, what: str, body=None):
        return client.request(method, f"/api/sessions{what}", json=body)

    def done(method: str, what: str, body=None):
        answer = ask(method, what, body)
        assert answer.status_code == 200, answer.text
        return answer.json()

    def halfway(method: str, what: str, body=None):
        snail.hold()
        going = others.submit(ask, method, what, body)
        wait_until_sync(snail.is_halfway, what="the start of the creature")
        return going

    def gave_way(answer, how: str) -> bool:
        said = answer.result(30)
        return said.status_code == 409 and f"was {how}" in said.text

    def saved() -> dict[str, str]:
        rows = done("GET", "?refresh=true")["sessions"]
        return {row["name"]: row["title"] for row in rows}

    def running() -> list[str]:
        return [one["session_id"] for one in done("GET", "/active")]

    def the_one_there() -> str:
        """The session that has begun to start, once the list has it."""
        wait_until_sync(lambda: len(running()) == 1, what="the session in the list")
        return running()[0]

    def conversations() -> dict[str, str]:
        return {row["saved_name"]: row["id"] for row in done("GET", "/open")}

    one = {"config_path": str(snail.folder), "pwd": str(tmp_path)}
    with others, server() as client:
        starting = halfway("POST", "/active/creature", one)
        session = the_one_there()
        done("DELETE", f"/active/{session}")
        assert gave_way(starting, "stopped")
        assert (saved(), running(), conversations()) == ({}, [], {})

        starting = halfway("POST", "/active/creature", one)
        (name,) = saved()
        assert done("PUT", f"/{name}/title", {"title": "Slow"})["title"] == "Slow"
        snail.let_go()
        session = starting.result(30).json()["session_id"]
        assert saved() == {name: "Slow"}
        done("DELETE", f"/active/{session}")

        coming = halfway("POST", f"/{name}/resume")
        assert done("PUT", f"/{name}/title", {"title": "Slower"})["title"] == "Slower"
        assert saved() == {name: "Slower"}
        done("DELETE", f"/active/{session}")
        assert gave_way(coming, "stopped")
        assert (saved(), running(), [*conversations()]) == (
            {name: "Slower"},
            [],
            [name],
        )

        coming = halfway("POST", f"/{name}/resume")
        done("POST", f"/open/{conversations()[name]}/end")
        assert gave_way(coming, "ended")
        assert (running(), conversations()) == ([], {})

        coming = halfway("POST", f"/{name}/resume")
        assert running() == []
        asked = [
            others.submit(ask, "GET", f"/active/{session}{what}")
            for what in ("", "/creatures")
        ]
        assert not wait(asked, timeout=0.5).done
        snail.let_go()
        whole, members = [one.result(30).json() for one in asked]
        assert (
            [one["name"] for one in members]
            == ["snail"]
            == [one["name"] for one in whole["creatures"]]
        )
        assert coming.result(30).status_code == 200 and running() == [session]
        done("DELETE", f"/active/{session}")

        quick = {"config_path": str(hare.folder), "pwd": str(tmp_path)}
        session = done("POST", "/active/creature", quick)["session_id"]
        members = f"/active/{session}/creatures"
        joining = halfway(
            "POST", members, {"name": "snail", "config_path": str(snail.folder)}
        )
        wait_until_sync(lambda: len(done("GET", members)) == 2, what="the new member")
        (joiner,) = [c for c in done("GET", members) if c["name"] == "snail"]
        done("DELETE", f"{members}/{joiner['creature_id']}")
        assert gave_way(joining, "stopped")
        assert [c["name"] for c in done("GET", members)] == ["hare"]
        done("DELETE", f"/active/{session}")
        before = saved()

        race = {"config_path": str(recipe), "pwd": str(tmp_path)}
        starting = halfway("POST", "/active/terrarium", race)
        session = the_one_there()
        done("DELETE", f"/active/{session}")
        assert gave_way(starting, "stopped")
        assert (saved(), running()) == (before, [])

        snail.let_go()
        done("POST", f"/{name}/resume")

    next_program(monkeypatch, "the next boot")
    others = ThreadPoolExecutor()
    snail.hold()
    with others, server() as client:
        wait_until_sync(snail.is_halfway, what="the return of the session")
        done("PUT", f"/{name}/title", {"title": "Slowest"})
        done("POST", f"/open/{conversations()[name]}/end")
        assert running() == [] and name not in conversations()
        assert saved()[name] == "Slowest"

    snail.let_go()
    next_program(monkeypatch, "the one after")
    with server() as client:
        wait_until_sync(
            lambda: client.app.state.restore_task.done(), what="the end of the restore"
        )
        assert running() == [] and name not in conversations()


async def test_a_start_on_another_machine_gives_way(tmp_path, monkeypatch):
    """stop of a first start there → a new name while it starts → deleted while it is
    opened again: nothing runs or stays on either machine."""
    monkeypatch.setattr(days, "DEFAULT_DAYS", 0)
    snail = SlowCreature(tmp_path / "snail", "snail")
    async with host_and_worker(tmp_path, monkeypatch) as one:

        async def done(method: str, what: str, body=None):
            answer = await one.http.request(method, f"/sessions{what}", json=body)
            assert answer.status_code == 200, answer.text
            return answer.json()

        async def halfway(method: str, what: str, body=None):
            snail.hold()
            going = asyncio.create_task(
                one.http.request(method, f"/sessions{what}", json=body)
            )
            await wait_until(snail.is_halfway, what="the start of the creature")
            return going

        async def nothing_is_left() -> bool:
            files = [
                *one.there.rglob("*.kohakutr"),
                *one.sessions.rglob("*.kohakutr"),
            ]
            return (
                not files and not len(one.engine) and not await done("GET", "/active")
            )

        async def gave_way(answer, how: str) -> bool:
            said = await answer
            return said.status_code == 409 and f"was {how}" in said.text

        there = {
            "config_path": str(snail.folder),
            "pwd": str(tmp_path),
            "on_node": "w1",
        }
        starting = await halfway("POST", "/active/creature", there)
        (session,) = one.engine._topology.graphs
        await done("DELETE", f"/active/{session}")
        assert await gave_way(starting, "stopped") and await nothing_is_left()

        starting = await halfway("POST", "/active/creature", there)
        (session,) = one.engine._topology.graphs
        await done("POST", f"/active/terrariums/{session}/rename", {"name": "Slow"})
        snail.let_go()
        assert (await starting).status_code == 200
        (row,) = await done("GET", "/active")
        assert row["name"] == "Slow"
        await done("DELETE", f"/active/{session}")

        again = f"/{session}/resume", {"on_node": "w1"}
        coming = await halfway("POST", *again)
        renamed = await done("PUT", f"/{session}/title", {"title": "Slower"})
        assert renamed["title"] == "Slower"
        (row,) = (await done("GET", ""))["sessions"]
        assert row["title"] == "Slower"
        await done("DELETE", f"/active/{session}")
        assert await gave_way(coming, "stopped")
        assert not len(one.engine) and await done("GET", "/active") == []
        coming = await halfway("POST", *again)
        await done("DELETE", f"/{session}")
        assert await gave_way(coming, "deleted") and await nothing_is_left()

        starting = await halfway("POST", "/active/creature", there)
        (session,) = one.engine._topology.graphs
        await done("DELETE", f"/{session}")
        assert await gave_way(starting, "deleted") and await nothing_is_left()


@pytest.mark.parametrize(
    ("team", "halfway"), [(False, "workspace_preflight"), (True, "resume")]
)
async def test_a_stop_goes_before_the_return_of_a_machine(
    tmp_path, monkeypatch, team, halfway
):
    """the program of a worker ends → it is there again and ``halfway`` in bringing back
    what it ran → the user stops that → it stays stopped, now and after the next time.

    In a ``team`` with a creature here, that one stays stopped too."""
    answers, received = asyncio.Event(), TerrariumSessionAdapter._received
    answers.set()
    asked = []

    async def slowly(self, message):
        if message.type.startswith(halfway):
            asked.append(message)
            await answers.wait()
        return await received(self, message)

    monkeypatch.setattr(TerrariumSessionAdapter, "_received", slowly)
    snail = SlowCreature(tmp_path / "snail", "snail")
    snail.let_go()
    async with host_and_worker(tmp_path, monkeypatch) as one:

        async def running() -> list:
            return (await one.http.get("/sessions/active")).json()

        body = {"config_path": str(snail.folder), "pwd": str(tmp_path)}
        made = await one.http.post(
            "/sessions/active/creature", json={**body, "on_node": "w1"}
        )
        session = made.json()["session_id"]
        if team:
            crab = SlowCreature(tmp_path / "crab", "crab")
            crab.let_go()
            near = await one.http.post(
                "/sessions/active/creature",
                json={**body, "config_path": str(crab.folder), "on_node": "_host"},
            )
            ends = [row.json()["creatures"][0]["creature_id"] for row in (near, made)]
            await one.service.connect(*ends, channel="line")

        answers.clear()
        await one.leave()
        await one.restart_worker()
        await wait_until(lambda: asked, what="the worker to be asked")
        stopping = asyncio.create_task(one.http.delete(f"/sessions/active/{session}"))
        for _ in range(20):
            await running()
        answers.set()
        stopped = await stopping
        assert stopped.status_code == 200, stopped.text
        assert stopped.json()["waiting"] == []
        returns = record_of(one.service).returns
        await wait_until(
            lambda: not (returns.settling or returns.coming or returns.rejoining),
            what="the end of the return",
        )
        assert await running() == []
        saved = (await one.http.get("/sessions", params={"refresh": True})).json()
        assert {row["stop_reason"] for row in saved["sessions"]} == {"user"}

        await one.leave()
        await one.restart_worker()
        again = await one.http.post(
            "/sessions/active/creature", json={**body, "on_node": "w1"}
        )
        assert [row["session_id"] for row in await running()] == [
            again.json()["session_id"]
        ]
        assert len(one.engine) == 1 and session not in one.engine._topology.graphs
