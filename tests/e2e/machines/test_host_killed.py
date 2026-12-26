"""E2E journeys: machines whose host, or all of them, are ended at once.

A host and its workers are real ``kt`` processes with homes of their own; the
only seam is the model (``KT_TEST_LLM_SCRIPT``).

Two machines keep working while their host is killed, twice. A writer on one machine sends
pages to an editor on the other. The host is ended at once in the middle of it,
and later once more while a message of the user waits for a machine that is off.
Every page and every message arrives exactly once, in the order it was sent.

A team of two creatures on the host and one on a worker is whole again after both
machines were ended, also when the worker comes later. The one whose conversation was
ended meanwhile stays ended, whichever machine starts first, until it is resumed.

A machine is off while its host starts again: what ran there, alone or in a team, is
away as before, and there again with its machine, each creature at what it was doing.
Two of them miss their folder: each says so where the user looks for it, also after one
more start of the host, and goes on with what it was doing once the user tries it again.

Two sessions of one machine are in a team by the same channel. Both hear it, also after
their machine, the host or both were ended, and one goes on hearing without the other.
What reaches one in the middle of its answer is not lost when all end at that moment.

A session is still starting on a machine when that machine, or the host, is ended. It is
in the list under its name, and its creatures ask and are set up as before.
"""

import re
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx
import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions.live.run_classes import (
    INTERRUPTED,
    read_run_classes,
    read_waiting_inputs,
)
from tests.e2e._kt import Kt, Server, free_port
from tests.helpers.machines.slow_start import SlowCreature
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(300)

PAGES = 8
TOKEN = "for-this-test"
OPTIONS = ("--dev", "--mode", "lab-host", "--lab-token", TOKEN, "--lab-bind")


def _send(page: int) -> dict:
    call = (
        "[/send_channel]\n@@channel=team\n"
        f"@@message=page {page} of the draft\n[send_channel/]"
    )
    # Slow enough that the pages take some seconds.
    return {"response": call, "delay_per_chunk": 0.05}


def _creature(kt: Kt, name: str) -> str:
    folder = kt.home / name
    folder.mkdir()
    (folder / "config.yaml").write_text(
        f"name: {name}\nsystem_prompt: You help.\ntool_format: bracket\n",
        encoding="utf-8",
    )
    return str(folder)


def test_messages_arrive_once_over_a_killed_host(tmp_path):
    host = Kt(tmp_path / "host", ["OK"])
    desk = Kt(
        tmp_path / "desk", [*map(_send, range(1, PAGES + 1)), "All pages are sent."]
    )
    laptop = Kt(tmp_path / "laptop", ["Noted."] * 40)
    door = f"127.0.0.1:{free_port()}"
    # ``--dev``: a server without the page, which nobody opens here.
    options = ("--dev", "--mode", "lab-host", "--lab-bind", door, "--lab-token", TOKEN)

    def join(kt: Kt, name: str):
        address = ("--host", f"ws://{door}", "--token", TOKEN)
        return kt.start("lab-client", *address, "--name", name)

    def connected(*names: str) -> None:
        def here() -> bool:
            clients = server.get("/api/lab/status")["clients"]
            return {one["node_id"] for one in clients} == set(names)

        wait_until_sync(here, what=f"{names} to be connected", timeout=60)

    def add(kt: Kt, name: str, node: str) -> tuple[str, str]:
        body = {
            "config_path": _creature(kt, name),
            "pwd": str(kt.work),
            "on_node": node,
        }
        made = server.post("/api/sessions/active/creature", body)
        return made["session_id"], made["creatures"][0]["creature_id"]

    def type_to(place: tuple[str, str], text: str, event_id: str):
        path = f"/api/sessions/{place[0]}/creatures/{place[1]}/input"
        body = {"content": text, "event_id": event_id}
        return server.post(path, body)["waiting"]

    def heard(server: Server) -> list[str]:
        """What reached the editor, in order."""
        path = f"/api/sessions/{editor[0]}/creatures/{editor[1]}/history"
        answer = server.http.get(path, params={"stream": "snapshot"})
        if answer.status_code != 200:
            return []
        said = [m["content"] for m in answer.json()["messages"] if m["role"] == "user"]
        return re.findall(
            r"page \d of the draft|Is it ready\?", "\n".join(map(str, said))
        )

    pages = [f"page {n} of the draft" for n in range(1, PAGES + 1)]
    with join(desk, "desk"), join(laptop, "laptop") as lid:
        with host.serve(*options) as server:
            connected("desk", "laptop")
            writer, editor = add(desk, "writer", "desk"), add(
                laptop, "editor", "laptop"
            )
            server.post(
                f"/api/sessions/topology/{writer[0]}/connect",
                {"sender": writer[1], "receiver": editor[1], "channel": "team"},
            )
            assert type_to(writer, "Send the draft", "first") is None
            wait_until_sync(lambda: pages[1] in heard(server), what="page 2")
            assert pages[-1] not in heard(server), "the writer was done too early"
        # Leaving the block ended the host at once; the writer goes on without it.

        with host.serve(*options, port=server.port) as server:
            connected("desk", "laptop")
            wait_until_sync(
                lambda: pages[-1] in heard(server), what="the last page", timeout=60
            )
            assert heard(server) == pages

            # The laptop goes off; what the user types for it waits.
            lid.kill()
            connected("desk")
            assert type_to(editor, "Is it ready?", "second")["machine"] == "laptop"

        with (
            host.serve(*options, port=server.port) as server,
            join(laptop, "laptop"),
        ):
            connected("desk", "laptop")
            resumed = server.http.post(
                f"/api/sessions/{editor[0]}/resume", json={"on_node": "laptop"}
            )
            assert resumed.status_code == 200, resumed.text
            wait_until_sync(
                lambda: heard(server)[-1:] == ["Is it ready?"],
                what="the message of the user",
                timeout=60,
            )
            assert heard(server) == [*pages, "Is it ready?"]


def test_a_team_is_whole_again_after_its_machines_were_ended(tmp_path):
    def speaks(*names: str) -> list:
        """What each says in the room when it is asked to, as often as needed."""
        return [
            {
                "match": f"Speak, {name}",
                "response": "[/send_channel]\n@@channel=plan\n"
                f"@@message=@all {name} speaks\n[send_channel/]",
            }
            for name in names
            for _ in range(8)
        ] + ["Noted."] * 40

    host = Kt(tmp_path / "host", speaks("mika", "otto"))
    bay = Kt(tmp_path / "bay", speaks("ren"))
    door = f"127.0.0.1:{free_port()}"
    port = free_port()

    def serve() -> Server:
        return host.serve(*OPTIONS, door, port=port)

    def join():
        address = ("--host", f"ws://{door}", "--token", TOKEN)
        return bay.start("lab-client", *address, "--name", "bay")

    def add(
        server: Server, kt: Kt, name: str, node: str, typed: str | None = None
    ) -> tuple[str, str]:
        body = {
            "config_path": _creature(kt, name),
            "pwd": str(kt.work),
            "on_node": node,
            "name": typed,
        }
        made = server.post("/api/sessions/active/creature", body)
        return made["session_id"], made["creatures"][0]["creature_id"]

    def connect(
        server: Server,
        sender: tuple[str, str],
        receiver: tuple[str, str],
        channel: str = "plan",
    ):
        body = {"sender": sender[1], "receiver": receiver[1], "channel": channel}
        server.post(f"/api/sessions/topology/{sender[0]}/connect", body)

    def room(server: Server) -> tuple[str, dict[str, dict]]:
        """The one session that runs, and its creatures by name."""
        for row in server.get("/api/sessions/active"):
            session = server.http.get(f"/api/sessions/active/{row['session_id']}")
            if session.status_code == 200:
                found = {one["name"]: one for one in session.json()["creatures"]}
                if "mika" in found:
                    return row["session_id"], found
        return "", {}

    def titles(server: Server) -> list[str]:
        """What the running sessions are called; empty while the graph differs."""
        listed = sorted(row["name"] for row in server.get("/api/sessions/active"))
        graphs = server.get("/api/runtime/graph")["graphs"]
        return listed if sorted(one["name"] for one in graphs) == listed else []

    def together(server: Server) -> bool:
        _id, found = room(server)
        away = [name for name, one in found.items() if "away_since" in one]
        return found.keys() == {"mika", "otto", "ren"} and not away

    def heard(server: Server, name: str) -> str:
        session_id, found = room(server)
        path = f"/api/sessions/{session_id}/creatures/{found[name]['creature_id']}"
        answer = server.http.get(f"{path}/history", params={"stream": "snapshot"})
        if answer.status_code != 200:
            return ""
        said = [m["content"] for m in answer.json()["messages"] if m["role"] == "user"]
        return "\n".join(map(str, said))

    rounds = 0

    def they_hear_each_other(server: Server) -> None:
        nonlocal rounds
        rounds += 1
        session_id, found = room(server)
        for speaker, listeners in {
            "ren": ("mika", "otto"),
            "mika": ("ren", "otto"),
        }.items():
            place = f"/api/sessions/{session_id}/creatures"
            to = found[speaker]["creature_id"]
            said = {
                "content": f"Speak, {speaker}",
                "event_id": f"{speaker}-{rounds}",
            }
            server.post(f"{place}/{to}/input", said)
            for one in listeners:
                wait_until_sync(
                    lambda: heard(server, one).count(f"{speaker} speaks") == rounds,
                    what=f"{one} to hear {speaker} in round {rounds}",
                    timeout=30,
                    interval=0.2,
                )

    def whole(server: Server) -> None:
        wait_until_sync(
            lambda: together(server), what="all three", timeout=60, interval=0.2
        )
        # Somebody opens it: the answer comes when the team is linked again.
        answer = server.post(f"/api/sessions/{room(server)[0]}/resume", {})
        assert answer["already_running"] and "absent" not in answer
        assert titles(server) == [called]
        they_hear_each_other(server)
        # The lists call them so too, also now that something was said.
        in_lists = lambda: [one["title"] for one in server.get("/api/sessions/open")]
        wait_until_sync(lambda: in_lists() == [called], what=f"{called} in the lists")

    with serve() as server, join():
        wait_until_sync(
            lambda: server.get("/api/lab/status")["clients"], what="bay", timeout=60
        )
        mika = add(server, host, "mika", "_host")
        otto = add(server, host, "otto", "_host")
        connect(server, mika, otto)
        # Mika and Otto also have a channel of their own, which holds them together.
        connect(server, mika, otto, "desk")
        ren = add(server, bay, "ren", "bay", typed="ren")
        ours, called = room(server)[0], "ren"
        # Whichever is listed first, they are called as a person called one of them, or
        # else like the session that the other one joined.
        if ren[0] < ours:
            called = "Harbour"
            path = f"/api/sessions/active/terrariums/{ours}/rename"
            server.post(path, {"name": called})
        alone = titles(server)
        assert len(alone) == 2 and called in alone, alone
        connect(server, ren, (ours, mika[1]))
        assert titles(server) == [called]
        # Apart again, each has its own name; otto heard the channel too.
        for listener in (mika, otto):
            ends = {"sender": ren[1], "receiver": listener[1], "channel": "plan"}
            server.post(f"/api/sessions/topology/{room(server)[0]}/disconnect", ends)
        wait_until_sync(lambda: titles(server) == alone, what=f"{alone} again")
        for listener in (mika, otto):
            connect(server, ren, (ours, listener[1]))
        connect(server, mika, ren)
        connect(server, mika, otto)
        whole(server)

    # What they saved is as a KT before format 4 left it.
    assert host.back_to_format_3() and bay.back_to_format_3()

    # Both were ended at once: nobody was asked to stop anything.
    with serve() as server:
        with join():
            whole(server)
        assert host.sessions(".kohakutr-v4") and bay.sessions(".kohakutr-v4")
        wait_until_sync(
            lambda: "away_since" in room(server)[1]["ren"], what="ren away", timeout=30
        )
        # The process of one machine is another one, the team is the same.
        with join():
            whole(server)

    def end(server: Server) -> tuple[str, str]:
        """End the team while one of its machines is away.

        Returns what it is saved as, and the session of the one that is away.
        """
        wait_until_sync(lambda: len(room(server)[1]) == 3, what="the team", timeout=60)
        away = room(server)[1]["ren"]["graph_id"]
        [row] = server.get("/api/sessions/open")
        path = f"/api/sessions/open/{row['conversation_id']}/end"
        assert server.post(path, {})["waiting"] == [{"name": called, "machine": "bay"}]
        return row["saved_name"], away

    # Ended while a machine is away, whose part is kept, and opened again.
    with serve() as server:
        saved, away = end(server)
        assert server.post(f"/api/sessions/active/{away}/keep", {})["kept"]
        # Asked for by the part that is not there.
        server.post(f"/api/sessions/{away}/resume", {})
        with join():
            whole(server)

    # Ended, it stays so in the new processes of both, whichever starts first.
    def stays_ended(server: Server) -> None:
        def has_ended() -> bool:
            status = server.get("/api/lab/status")
            there = status["clients"] and not status["returning"]
            return bool(there) and not server.get("/api/sessions/open")

        wait_until_sync(has_ended, what="it to be ended", timeout=60, interval=0.2)
        assert room(server) == ("", {})
        # Asked for by hand, it is the whole team.
        server.post(f"/api/sessions/{saved}/resume", {})
        whole(server)

    with serve() as server:
        end(server)
    with serve() as server, join():
        stays_ended(server)
    with serve() as server:
        end(server)
    with join(), serve() as server:
        stays_ended(server)

    with serve() as server:
        wait_until_sync(
            lambda: room(server)[1].keys() == {"mika", "otto", "ren"},
            what="the team with the absent one",
            timeout=60,
        )
        session_id, found = room(server)
        assert found["ren"]["home_node"] == "bay"
        assert 0 < found["ren"]["away_since"] < time.time()

        # A stop and a resume without it lose it neither.
        server.http.delete(f"/api/sessions/active/{session_id}").raise_for_status()
        # Meanwhile it is one saved session, which says what of it is not here.
        (row,) = server.get("/api/sessions")["sessions"]
        assert set(row["agents"]) == {"mika", "otto", "ren"}
        # The words of either machine find it, also those of both at once.
        for words in ("mika", "ren", "mik ren"):
            found = server.get("/api/sessions", search=words)
            names = [one["name"] for one in found["sessions"]]
            assert (names, found["total"]) == ([row["name"]], 1), words
        assert server.get("/api/sessions", search="mika nobody")["total"] == 0
        saved = f"/api/sessions/{row['name']}/history"
        index = server.get(saved)
        parts = {
            tuple(part["agents"]): (part["node_id"], part["state"])
            for part in index["parts"]
        }
        assert "ch:plan" in index["targets"]
        assert parts == {("mika", "otto"): ("_host", ""), ("ren",): ("bay", "away")}
        for name, other in (("mika", "ren"), ("ren", "mika")):
            told = str(server.get(f"{saved}/{name}")["events"])
            assert f"Speak, {name}" in told and f"{other} speaks" in told
        said = [m["content"] for m in server.get(f"{saved}/ch:plan")["messages"]]
        for name in ("ren", "mika"):
            assert said.count(f"@all {name} speaks") == rounds
        answer = server.post(f"/api/sessions/{row['name']}/resume", {})
        assert [one["name"] for one in answer["absent"]] == ["ren"]
        with join():
            whole(server)

    # Deleted while its machine is away, a member is out of the team for good.
    with serve() as server:
        wait_until_sync(lambda: len(room(server)[1]) == 3, what="the team", timeout=60)
        ren_session = room(server)[1]["ren"]["graph_id"]
        server.http.delete(f"/api/sessions/{ren_session}").raise_for_status()
        wait_until_sync(
            lambda: room(server)[1].keys() == {"mika", "otto"},
            what="the two that are left",
            timeout=30,
        )
    with serve() as server, join():
        wait_until_sync(
            lambda: server.get("/api/lab/status")["clients"] and room(server)[1],
            what="both machines",
            timeout=60,
        )
        session_id, found = room(server)
        assert found.keys() == {"mika", "otto"}
        answer = server.post(f"/api/sessions/{session_id}/resume", {})
        assert answer["already_running"] and "absent" not in answer
        (row,) = server.get("/api/sessions")["sessions"]
        assert (row["parts"], set(row["agents"])) == ([], {"mika", "otto"})


def test_who_is_away_is_the_same_after_the_host_was_ended(tmp_path):
    """A session on one machine and a team on two: one machine is off, the host restarts.

    A page is told the same as before: who is away, where and since when. What was
    ended or removed meanwhile does not come back with the machine, the others do: one
    in the middle of an answer does not begin it again, as its machine was killed, but
    reads what was typed after it; a stopped one stays stopped.
    """
    host = Kt(tmp_path / "host", ["Noted."] * 40)
    long = {"match": "Tell me all", "response": "word " * 400, "delay_per_chunk": 0.5}
    goes_on = {"match": "was cut off", "response": "Here is the rest."}
    script = [long, goes_on, *["Noted."] * 40]
    kts = {name: Kt(tmp_path / name, script) for name in ("desk", "bay")}
    door, port = f"127.0.0.1:{free_port()}", free_port()

    def join(name: str):
        address = ("--host", f"ws://{door}", "--token", TOKEN)
        return kts[name].start("lab-client", *address, "--name", name)

    def here(server: Server, *names: str) -> None:
        def connected() -> set[str]:
            clients = server.get("/api/lab/status")["clients"]
            return {one["node_id"] for one in clients}

        wait_until_sync(lambda: connected() == {*names}, what=str(names), timeout=60)

    def add(server: Server, name: str, node: str) -> tuple[str, str]:
        kt = kts[node]
        folder = kt.home / f"of-{name}"
        folder.mkdir()
        body = {"config_path": _creature(kt, name), "pwd": str(folder)}
        made = server.post("/api/sessions/active/creature", {**body, "on_node": node})
        return made["session_id"], made["creatures"][0]["creature_id"]

    def team_of(server: Server, place: tuple[str, str]) -> dict[str, dict]:
        answer = server.http.get(f"/api/sessions/active/{place[0]}")
        rows = answer.json()["creatures"] if answer.status_code == 200 else ()
        return {one["name"]: one for one in rows}

    def is_here(server: Server, name: str) -> bool:
        row = team_of(server, tom).get(name)
        return row is not None and not row.keys() & {"away_since", "return_failed"}

    def failed(server: Server) -> dict[str, dict]:
        """The sessions that did not come back, by the names of their creatures."""
        rows = server.get("/api/sessions/restore-state")["rows"]
        return {" ".join(one["names"]): one for one in rows if one["failed"]}

    def says_why(server: Server) -> None:
        """Both say that their folder is missing, wherever a page shows them."""
        wait_until_sync(
            lambda: failed(server).keys() == {"solo", "lea"},
            what="the reasons",
            timeout=60,
        )
        rows = {one["name"]: one for one in server.get("/api/sessions")["sessions"]}
        (tom_row,) = [r for r in rows.values() if tom[0] in str(r.get("parts"))]
        parts = {one["name"]: one for one in tom_row["parts"]}
        graphs = server.get("/api/runtime/graph")["graphs"]
        drawn = {one["name"]: one for g in graphs for one in g["creatures"]}
        assert "solo" not in drawn
        told = {
            "solo": [rows[solo[0]]],
            "lea": [parts[lea[0]], drawn["lea"], team_of(server, tom)["lea"]],
        }
        for name, places in told.items():
            why = failed(server)[name]
            assert why["node_id"] == "desk" and why["again_at"] is None
            assert f"of-{name}" in why["failed"]
            for place in places:
                assert (
                    place.get("return_failed", {}).get("error") == why["failed"]
                ), place
        assert rows[solo[0]]["stop_reason"] == "crash"
        chat = f"/api/sessions/{tom[0]}/creatures/{lea[1]}/history"
        assert "To lea" in str(server.get(chat))

    def told(server: Server) -> dict:
        """What a page is told of the machine that is away and of its creatures."""
        graphs = server.get("/api/runtime/graph")["graphs"]
        keys = ("home_node", "away_since", "held")
        return {
            "machines": server.get("/api/lab/status")["away"],
            "team": {
                name: [one.get(key) for key in keys]
                for name, one in team_of(server, tom).items()
            },
            "graph": {
                one["name"]: [one.get(key) for key in keys]
                for graph in graphs
                for one in graph["creatures"]
            },
            "alone": server.http.get(f"/api/sessions/active/{solo[0]}").json(),
        }

    def said(server: Server, place: tuple[str, str]) -> list[str]:
        path = f"/api/sessions/{place[0]}/creatures/{place[1]}/history"
        answer = server.http.get(path, params={"stream": "snapshot"})
        rows = answer.json()["messages"] if answer.status_code == 200 else ()
        return [str(one["content"]) for one in rows if one["role"] != "system"]

    def type_to(server: Server, place: tuple[str, str], text: str) -> None:
        path = f"/api/sessions/{place[0]}/creatures/{place[1]}/input"
        server.post(path, {"content": text, "event_id": text})

    with join("bay"):
        with host.serve(*OPTIONS, door, port=port) as server, join("desk") as desk:
            here(server, "desk", "bay")
            solo, over = add(server, "solo", "desk"), add(server, "over", "desk")
            lea, tom = add(server, "lea", "desk"), add(server, "tom", "bay")
            out, still = add(server, "out", "desk"), add(server, "still", "desk")
            for one in (lea, out):
                body = {"sender": tom[1], "receiver": one[1], "channel": "plan"}
                server.post(f"/api/sessions/topology/{tom[0]}/connect", body)
            wait_until_sync(
                lambda: team_of(server, tom).keys() == {"tom", "lea", "out"},
                what="the team",
            )
            of_solo = f"/api/sessions/{solo[0]}/history"
            assert server.get(of_solo)["stop_reason"] is None
            type_to(server, still, "Wait here")
            wait_until_sync(lambda: "Noted." in said(server, still), what="still")
            server.post(f"/api/sessions/{still[0]}/creatures/{still[1]}/stop", {})
            type_to(server, lea, "To lea")
            wait_until_sync(lambda: "Noted." in said(server, lea), what="lea to answer")
            type_to(server, solo, "Tell me all")
            at = f"/api/sessions/{solo[0]}/creatures/{solo[1]}/history"
            wait_until_sync(
                lambda: "Tell me all" in str(server.get(at)), what="solo to begin"
            )
            type_to(server, solo, "And then?")
            (copy,) = [p for p in host.sessions(".kohakutr") if solo[0] in p.name]
            wait_until_sync(
                lambda: read_run_classes(copy) == {"solo": INTERRUPTED}
                and read_waiting_inputs(copy).get("solo"),
                what="the turn of solo and what waits for it to be noted",
            )
            desk.kill()
            here(server, "bay")
            assert server.get(of_solo)["stop_reason"] == "away"
            rows = server.get("/api/sessions/open")
            (row,) = [r for r in rows if r["saved_name"] == over[0]]
            server.post(f"/api/sessions/open/{row['conversation_id']}/end", {})
            at = f"/api/sessions/active/{tom[0]}/creatures/{out[1]}"
            server.http.delete(at).raise_for_status()
            before = told(server)
            (machine,) = before["machines"]
            assert {solo[0], still[0], lea[0]} < {*machine["sessions"]}
            assert before["team"]["lea"][:2] == ["desk", machine["last_seen"]]
            assert before["team"].keys() == {"tom", "lea"}

        with host.serve(*OPTIONS, door, port=port) as server:
            here(server, "bay")
            wait_until_sync(lambda: is_here(server, "tom"), what="tom")
            assert told(server) == before
            # Whether it goes on there cannot be known here.
            at = f"/api/sessions/{tom[0]}/creatures/{lea[1]}/history?limit=400"
            assert server.get(at)["is_processing"] is None
            opened = server.post(f"/api/sessions/{lea[0]}/resume", {})
            assert opened["already_running"]
            assert [one["name"] for one in opened["absent"]] == ["lea"]

            for name in ("solo", "lea"):
                folder = kts["desk"].home / f"of-{name}"
                folder.rename(folder.with_name(f"was-{name}"))
            with join("desk"):
                here(server, "bay", "desk")
                says_why(server)
                type_to(server, (tom[0], lea[1]), "While you were away")
        with host.serve(*OPTIONS, door, port=port) as server:
            with join("desk"):
                here(server, "bay", "desk")
                says_why(server)
                type_to(server, (tom[0], lea[1]), "While you were gone")
                for name in ("solo", "lea"):
                    folder = kts["desk"].home / f"of-{name}"
                    folder.with_name(f"was-{name}").rename(folder)
                    again = {"path": failed(server)[name]["path"]}
                    done = server.post("/api/sessions/restore-state/retry", again)
                    assert done["status"] == "restored", done
                assert failed(server) == {}
                wait_until_sync(lambda: is_here(server, "lea"), what="lea", timeout=60)
                wait_until_sync(
                    lambda: all(
                        str(said(server, lea)).count(f"While you were {how}") == 1
                        for how in ("away", "gone")
                    ),
                    what="what was typed to it",
                )
                assert team_of(server, tom).keys() == {"tom", "lea"}
                # What was typed is answered; the answer that was cut off is not begun again.
                wait_until_sync(
                    lambda: said(server, solo)[-2:] == ["And then?", "Noted."],
                    what="solo to answer",
                    timeout=60,
                )
                heard = said(server, solo)
                assert "Here is the rest." not in str(heard)
                assert str(heard).count("Tell me all") == 1
                assert str(heard).count("And then?") == 1
                for one in (solo, still):
                    wait_until_sync(
                        lambda: team_of(server, one), what="its session", timeout=60
                    )
                assert team_of(server, solo)["solo"]["home_node"] == "desk"
                assert team_of(server, still)["still"]["running"] is False
                assert not team_of(server, over)
                assert server.get("/api/lab/status")["away"] == []
                was_here = time.time()
        # Ended while the machine was here, the host knows when that was.
        with host.serve(*OPTIONS, door, port=port) as server:
            here(server, "bay")
            wait_until_sync(
                lambda: "lea" in team_of(server, tom), what="the team", timeout=30
            )
            since = team_of(server, tom)["lea"]["away_since"]
            assert was_here - 60 < since < time.time()


def test_two_sessions_of_one_machine_hear_one_channel_each_by_itself(tmp_path):
    speak = {
        "match": "Speak",
        "response": "[/send_channel]\n@@channel=plan\n@@message=@all tom speaks\n"
        "[send_channel/]",
    }
    long = {"match": "Write", "response": "word " * 150, "delay_per_chunk": 0.1}
    host, desk, bay = (
        Kt(tmp_path / name, [*said, *["Noted."] * 40])
        for name, said in (("host", []), ("desk", [long]), ("bay", [speak] * 12))
    )
    door, port = f"127.0.0.1:{free_port()}", free_port()

    def join(kt: Kt, name: str):
        address = ("--host", f"ws://{door}", "--token", TOKEN, "--name", name)
        return kt.start("lab-client", *address)

    def add(server: Server, kt: Kt, name: str, node: str) -> tuple[str, str]:
        body = {"config_path": _creature(kt, name), "pwd": str(kt.work)}
        made = server.post("/api/sessions/active/creature", {**body, "on_node": node})
        return made["session_id"], made["creatures"][0]["creature_id"]

    def there(server: Server, session: str = "") -> set[str]:
        """Who is in the team, that of tom without a ``session``, and not away."""
        answer = server.http.get(f"/api/sessions/active/{session or tom[0]}")
        rows = answer.json()["creatures"] if answer.status_code == 200 else ()
        return {one["name"] for one in rows if "away_since" not in one}

    def read(server: Server, place: tuple[str, str], role: str) -> list[str]:
        path = f"/api/sessions/{place[0]}/creatures/{place[1]}/history"
        answer = server.http.get(path, params={"stream": "snapshot"})
        rows = answer.json()["messages"] if answer.status_code == 200 else ()
        return [str(one["content"]) for one in rows if one["role"] == role]

    def heard(server: Server, place: tuple[str, str]) -> list[str]:
        """The id of each message it was given, by itself or after a restart."""
        path = f"/api/sessions/{place[0]}/creatures/{place[1]}/history"
        answer = server.http.get(path, params={"stream": "events", "limit": 2000})
        rows = answer.json()["events"] if answer.status_code == 200 else ()
        given = (one for one in rows if one["type"] in ("slip", "inbound_message"))
        texts = (str(one.get("slip_text") or one.get("content")) for one in given)
        return [one for text in texts for one in re.findall(r"tom, id (\w+)", text)]

    def say(server: Server, place: tuple[str, str], text: str) -> None:
        to = f"/api/sessions/{place[0]}/creatures/{place[1]}/input"
        server.post(to, {"content": text, "event_id": f"{text} {uuid4().hex}"})

    times = {"lea": 0, "out": 0}

    def hear(server: Server, *names: str) -> None:
        """The team is tom and these; each of them hears once what tom says now, and a
        machine that ends then still knows it."""
        team = {"tom", *names}
        wait_until_sync(
            lambda: there(server) == team, what=str(team), timeout=60, interval=0.2
        )
        say(server, tom, "Speak")
        for name in names:
            times[name] += 1
        wait_until_sync(
            lambda: {n: len(heard(server, at)) for n, at in places.items()} == times,
            what=f"{names} to hear tom",
            timeout=30,
            interval=0.2,
        )

    def serve() -> Server:
        return host.serve(*OPTIONS, door, port=port)

    with join(bay, "bay"):
        with serve() as server:
            with join(desk, "desk"):
                wait_until_sync(
                    lambda: len(server.get("/api/lab/status")["clients"]) == 2,
                    what="both machines",
                    timeout=60,
                )
                tom = add(server, bay, "tom", "bay")
                places = {name: add(server, desk, name, "desk") for name in times}
                for one in places.values():
                    body = {"sender": tom[1], "receiver": one[1], "channel": "plan"}
                    server.post(f"/api/sessions/topology/{tom[0]}/connect", body)
                hear(server, "lea", "out")
            wait_until_sync(lambda: there(server) == {"tom"}, what="the two away")
            with join(desk, "desk"):
                hear(server, "lea", "out")
    # All were ended, and the machine that joins the two comes back last.
    with serve() as server, join(desk, "desk"):
        wait_until_sync(
            lambda: all(n in there(server, at[0]) for n, at in places.items()),
            what="the two without tom",
            timeout=30,
            interval=0.2,
        )
        with join(bay, "bay"):
            hear(server, "lea", "out")
            # In the middle of an answer; all end as soon as tom is told that it is said.
            say(server, places["lea"], "Write")
            wait_until_sync(
                lambda: "word word" in str(read(server, places["lea"], "assistant")),
                what="lea to write",
            )
            before = len(read(server, tom, "assistant"))
            say(server, tom, "Speak")
            wait_until_sync(
                lambda: len(read(server, tom, "assistant")) >= before + 2,
                what="tom to be told",
            )
            desk.power_off()
            host.power_off()
            times.update({name: before + 1 for name, before in times.items()})
    with join(bay, "bay"):
        # The host and that machine were ended.
        with join(desk, "desk"):
            with serve() as server:
                hear(server, "lea", "out")
            # Only the host was.
            with serve() as server:
                hear(server, "lea", "out")
                body = {"sender": tom[1], "receiver": places["lea"][1]}
                server.post(
                    f"/api/sessions/topology/{tom[0]}/disconnect",
                    {**body, "channel": "plan"},
                )
                hear(server, "out")
            with serve() as server:
                hear(server, "out")
        with serve() as server:
            with join(desk, "desk"):
                hear(server, "out")
                wait_until_sync(
                    lambda: "lea" in there(server, places["lea"][0]),
                    what="lea, who is in no team now",
                    timeout=30,
                )
                body = {"sender": tom[1], "receiver": places["lea"][1]}
                server.post(
                    f"/api/sessions/topology/{tom[0]}/connect",
                    {**body, "channel": "plan"},
                )
                # What lea missed is given to it now.
                times["lea"] = times["out"]
                hear(server, "lea", "out")
        # The host and that machine were ended again; nothing is given a second time.
        with serve() as server:
            with join(desk, "desk"):
                hear(server, "lea", "out")
            # That machine is gone for good: the user resumes both on the host, and they
            # hear what was said meanwhile.
            wait_until_sync(lambda: there(server) == {"tom"}, what="the two away")
            before = len(read(server, tom, "assistant"))
            say(server, tom, "Speak")
            wait_until_sync(
                lambda: len(read(server, tom, "assistant")) >= before + 2,
                what="tom to have spoken",
                timeout=30,
            )
            sessions = [session for session, _creature_id in places.values()]
            team = [{"sid": tom[0], "on_node": "bay"}]
            team += [{"sid": session, "on_node": "_host"} for session in sessions]
            body = {
                "on_node": "_host",
                "members": team,
                "member_pwd_overrides": dict.fromkeys(sessions, str(host.work)),
            }
            server.post(f"/api/sessions/{sessions[0]}/resume", body)
            times.update({name: before + 1 for name, before in times.items()})
            wait_until_sync(
                lambda: {n: len(heard(server, at)) for n, at in places.items()}
                == times,
                what="both to hear what was said meanwhile",
                timeout=30,
            )
            hear(server, "lea", "out")
            lea, out = (heard(server, place) for place in places.values())
            assert sorted(lea) == sorted(out) == sorted(set(out))


def test_a_start_that_was_cut_is_what_it_would_have_been(tmp_path):
    """A team is starting on a worker that is ended, then a creature as the host is.

    The team is in the list under its name, to be opened again. All of them ask before
    they change something, and keep what the user switched meanwhile.
    """
    host, bay = (Kt(tmp_path / name, ["Noted."] * 40) for name in ("host", "bay"))
    door, port = f"127.0.0.1:{free_port()}", free_port()
    late = SlowCreature(tmp_path / "late", "late")
    team = tmp_path / "team"
    team.mkdir()
    (team / "terrarium.yaml").write_text(
        "terrarium: {name: duo, creatures: ["
        f'{{name: first, base_config: "{_creature(bay, "first")}"}}, '
        f'{{name: second, base_config: "{late.folder.as_posix()}"}}]}}\n'.replace(
            "\\", "/"
        ),
        encoding="utf-8",
    )
    of_bay = {"pwd": str(bay.work), "on_node": "bay", "watched": True}

    def join():
        address = ("--host", f"ws://{door}", "--token", TOKEN, "--name", "bay")
        return bay.start("lab-client", *address)

    def here(server: Server, count: int) -> None:
        def connected() -> bool:
            return len(server.get("/api/lab/status")["clients"]) == count

        wait_until_sync(connected, what=f"{count} machines", timeout=60)

    def order(server: Server, kind: str, body: dict) -> int:
        """The status of a start; 0 when there was no answer."""
        try:
            url = f"/api/sessions/active/{kind}"
            return server.http.post(url, json=of_bay | body).status_code
        except httpx.HTTPError:
            return 0

    def switched(server: Server, session: dict) -> dict[str, tuple[bool, bool]]:
        """Of each creature, whether it asks and whether it has goals."""
        found = {}
        for one in session["creatures"]:
            at = f"/api/sessions/{session['session_id']}/creatures"
            rows = server.get(f"{at}/{one['creature_id']}/modules")["modules"]
            on = {
                row["name"]: row["enabled"] for row in rows if row["type"] == "plugin"
            }
            found[one["name"]] = (on["permgate"], on["goal"])
        return found

    def persistent(server: Server, session: dict, args: str) -> str:
        """What the first of a session answers to a command for its persistent mode."""
        first = session["creatures"][0]["creature_id"]
        at = f"/api/sessions/{session['session_id']}/creatures/{first}/command"
        return server.post(at, {"command": "persistent", "args": args})["output"]

    def kept_here(session_id: str) -> tuple[bool, bool]:
        """Whether the host's copy knows both things that were switched by hand."""
        (copy,) = host.sessions(f"{session_id}.kohakutr")
        store = SessionStore.open_readonly(copy)
        try:
            plugins = store.state.get("first:plugin_selection") or "goal"
            mode = store.state.get('plugin-state:["first","persistent","state"]') or {}
            return "goal" not in plugins, mode.get("on", False)
        finally:
            store.close(update_status=False)

    with ThreadPoolExecutor(1) as pool:
        with host.serve(*OPTIONS, door, port=port) as server:
            with join() as worker:
                here(server, 1)
                server.post("/api/setup/approvals", {"choice": "ask"})
                body = {"config_path": str(team), "name": "Later"}
                told = pool.submit(order, server, "terrarium", body)
                wait_until_sync(late.is_halfway, what="the start", timeout=60)
                worker.kill()
                assert told.result(60) == 502
            late.let_go()
            with join() as worker:
                here(server, 1)
                (row,) = server.get("/api/sessions", refresh="true")["sessions"]
                opened = server.post(
                    f"/api/sessions/{row['name']}/resume", {"on_node": "bay"}
                )["session"]
                assert opened["name"] == "Later"
                assert switched(server, opened) == {
                    "first": (True, True),
                    "second": (True, True),
                }

                # Switched by hand, and the machine is ended before anything else is said.
                sid = opened["session_id"]
                first = opened["creatures"][0]["creature_id"]
                at = f"/api/sessions/{sid}/creatures/{first}/modules/plugin/goal/toggle"
                server.post(at, {})
                assert switched(server, opened)["first"] == (True, False)
                assert "is on" in persistent(server, opened, "on")
                both = (True, True)
                wait_until_sync(lambda: kept_here(sid) == both, what="the copy")
                worker.kill()
                here(server, 0)
            with join():
                here(server, 1)
                again = server.post(f"/api/sessions/{sid}/resume", {"on_node": "bay"})
                assert switched(server, again["session"]) == {
                    "first": (True, False),
                    "second": (True, True),
                }
                assert "is on" in persistent(server, again["session"], "status")

        with join():
            with host.serve(*OPTIONS, door, port=port) as server:
                here(server, 1)
                late.hold()
                body = {"config_path": str(late.folder), "name": "Alone"}
                told = pool.submit(order, server, "creature", body)
                wait_until_sync(late.is_halfway, what="the start", timeout=60)
                server.kill()
                assert told.result(60) == 0
            with host.serve(*OPTIONS, door, port=port) as server:
                here(server, 1)

                def alone(is_running: bool) -> dict | None:
                    for one in server.get("/api/sessions/active"):
                        if one["name"] != "Alone":
                            continue
                        shown = server.get(f"/api/sessions/active/{one['session_id']}")
                        if shown["creatures"][0]["running"] is is_running:
                            return shown
                    return None

                wait_until_sync(lambda: alone(False), what="the session", timeout=60)
                late.let_go()
                wait_until_sync(lambda: alone(True), what="its creature", timeout=60)
                assert switched(server, alone(True)) == {"Alone": (True, True)}
