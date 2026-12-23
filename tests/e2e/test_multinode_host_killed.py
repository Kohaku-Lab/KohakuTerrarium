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
"""

import re

import pytest

from tests.e2e._kt import Kt, Server, free_port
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
                f"@@message={name} speaks\n[send_channel/]",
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

    def add(server: Server, kt: Kt, name: str, node: str) -> tuple[str, str]:
        body = {
            "config_path": _creature(kt, name),
            "pwd": str(kt.work),
            "on_node": node,
        }
        made = server.post("/api/sessions/active/creature", body)
        return made["session_id"], made["creatures"][0]["creature_id"]

    def connect(server: Server, sender: tuple[str, str], receiver: tuple[str, str]):
        body = {"sender": sender[1], "receiver": receiver[1], "channel": "plan"}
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
        they_hear_each_other(server)

    with serve() as server, join():
        wait_until_sync(
            lambda: server.get("/api/lab/status")["clients"], what="bay", timeout=60
        )
        mika = add(server, host, "mika", "_host")
        connect(server, mika, add(server, host, "otto", "_host"))
        ren = add(server, bay, "ren", "bay")
        connect(server, (room(server)[0], mika[1]), ren)
        connect(server, ren, mika)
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

    def end_ren(server: Server) -> str:
        """End the conversation of the one that is away; returns its session."""
        wait_until_sync(lambda: len(room(server)[1]) == 3, what="the team", timeout=60)
        ren_session = room(server)[1]["ren"]["graph_id"]
        rows = server.get("/api/sessions/open")
        (row,) = [one for one in rows if one["saved_name"] == ren_session]
        path = f"/api/sessions/open/{row['conversation_id']}/end"
        assert server.post(path, {})["waiting"] == [{"name": "ren", "machine": "bay"}]
        return ren_session

    # Ended while its machine is away, and kept after all.
    with serve() as server:
        ren_session = end_ren(server)
        assert server.post(f"/api/sessions/active/{ren_session}/keep", {})["kept"]
        with join():
            whole(server)

    # Ended, it stays so in the new processes of both, whichever starts first.
    def stays_ended(server: Server) -> None:
        def has_ended() -> bool:
            rows = server.get("/api/sessions/open")
            there = server.get("/api/lab/status")["clients"]
            return bool(there) and ren_session not in {r["saved_name"] for r in rows}

        wait_until_sync(has_ended, what="ren to be ended", timeout=60, interval=0.2)
        both = {"mika", "otto"}
        wait_until_sync(lambda: room(server)[1].keys() == both, what="two", timeout=60)
        answer = server.post(f"/api/sessions/{room(server)[0]}/resume", {})
        assert answer["already_running"] and "absent" not in answer
        # Asked for by hand, it is back in its team.
        server.post(f"/api/sessions/{ren_session}/resume", {})
        whole(server)

    with serve() as server:
        end_ren(server)
    with serve() as server, join():
        stays_ended(server)
    with serve() as server:
        end_ren(server)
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
        assert found["ren"]["away_since"] == 0

        # A stop and a resume without it lose it neither.
        server.http.delete(f"/api/sessions/active/{session_id}").raise_for_status()
        answer = server.post(f"/api/sessions/{session_id}/resume", {})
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
        listed = server.get("/api/sessions")["sessions"]
        assert ren_session not in {one["name"] for one in listed}
