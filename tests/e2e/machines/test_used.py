"""E2E journey: a person works on another computer that joined, from the page of this one.

Both ends are real ``kt`` processes with homes of their own; the only seam is the model
(``KT_TEST_LLM_SCRIPT``). Nothing of the other computer is known here: its folders are
looked at there, a package is installed there and one of its creatures starts there. What
only this computer has is offered for it too, and a start brings it there, also one
by an agent that manages KT. The creature
comes into a session of this computer by a channel, and is known to the others by its
name; while its computer is off the session stays one in the list. The worker ends with a creature in the middle of an answer and is started again:
the session is there again with what was answered so far, never missing in between, and
the rest waits for the person.
"""

import json
import re
import shutil
import signal
import sys
from pathlib import Path

import pytest

from tests.e2e._kt import Kt, free_port
from tests.e2e.machines.test_comes_back import (
    ASKED,
    STEPS,
    Chat,
    _two_machines,
)
from tests.helpers.managers.outside_agent import Machine, kt_link
from tests.helpers.machines.slow_start import SlowCreature
from tests.helpers.packages.git_tree import Tree
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(300)


def _config(folder, name: str) -> str:
    folder.mkdir(parents=True)
    text = f"name: {name}\nsystem_prompt: You help.\n"
    (folder / "config.yaml").write_text(text, encoding="utf-8")
    return str(folder)


def _package(root, name: str = "shorebirds", creature: str = "bay") -> str:
    """A package on the disk with one creature."""
    _config(root / "creatures" / creature, creature)
    (root / "kohaku.yaml").write_text(
        f"name: {name}\nversion: 1.0.0\ncreatures:\n  - name: {creature}\n",
        encoding="utf-8",
    )
    return str(root)


def test_a_person_works_on_a_machine_that_joined(tmp_path):
    slow = {"response": "".join(STEPS), "delay_per_chunk": 0.25}
    host = Kt(tmp_path / "host", ["The kiln has heard."] * 5)
    desk = Kt(tmp_path / "desk", ["Hello.", slow])
    source = _package(desk.home / "birds")
    kiln = _config(host.home / "kiln", "kiln")
    _config(host.home / "kt" / "project" / "creatures" / "heron", "heron")
    # Each has a project of its own.
    _config(desk.home / "kt" / "project" / "creatures" / "tern", "tern")
    host.run("install", _package(host.home / "woods", "woodland", "owl"))
    agent = Machine(tmp_path / "agent")
    with _two_machines(host, desk) as both:
        server = both.server
        wait_until_sync(both.connected, what="the desk", timeout=90)

        # Its folders, from its home folder on.
        listing = server.get("/api/files/browse", node="desk")
        home = listing["roots"][0]["path"]
        assert home == str(desk.home)
        inside = server.http.get(
            "/api/files/browse", params={"node": "desk", "path": home}
        ).json()
        assert {"birds", "work"} <= {one["name"] for one in inside["directories"]}

        # A package of its own.
        def packages(node):
            found = server.get("/api/studio/packages", on_node=node)
            return {one["name"] for one in found}

        spec = {"spec": source, "on_node": "desk"}
        server.post("/api/catalog/marketplace/install", spec)
        assert ("shorebirds" in packages("desk"), packages("_host")) == (
            True,
            {"", "woodland"},
        )

        # The next version comes as a zip file of this computer, and a change made there
        # stays.
        prompt = desk.home / "kt" / "packages" / "shorebirds" / "creatures" / "bay"
        with (prompt / "config.yaml").open("a", encoding="utf-8") as config:
            config.write("description: Mine\n")
        manifest = desk.home / "birds" / "kohaku.yaml"
        newer = manifest.read_text("utf-8").replace("1.0.0", "2.0.0")
        manifest.write_text(newer, encoding="utf-8")
        packed = shutil.make_archive(str(host.home / "birds"), "zip", source)
        answer = server.http.post(
            "/api/catalog/marketplace/install-file",
            params={"filename": "birds.zip", "on_node": "desk"},
            content=Path(packed).read_bytes(),
        )
        answer.raise_for_status()
        assert answer.json()["name"] == "shorebirds"
        assert "creatures/bay/config.yaml" in answer.json()["notes"][0]["text"]
        assert "description: Mine" in (prompt / "config.yaml").read_text("utf-8")
        [bird] = [
            one
            for one in server.get("/api/studio/packages", on_node="desk")
            if one["name"] == "shorebirds"
        ]
        assert (bird["version"], bird["updates"], bird["lacks"]) == ("2.0.0", False, [])

        offered = server.get("/api/configs/creatures", on_node="desk")
        own = {one["name"]: one for one in offered if not one.get("from_here")}
        assert set(own) == {"bay", "tern"}
        found = own["bay"]

        # What only this computer has comes along with a start: a package, a folder.
        brought = {one["name"]: one for one in offered if one.get("from_here")}
        assert {name: one.get("installs") for name, one in brought.items()} == {
            "owl": "woodland",
            "heron": None,
        }
        for name, one in brought.items():
            body = {"config_path": one["path"], "on_node": "desk"}
            began = server.post("/api/sessions/active/creature", body)
            [creature] = began["creatures"]
            assert (creature["name"], creature["home_node"]) == (name, "desk")
            server.http.delete(
                f"/api/sessions/active/{began['session_id']}"
            ).raise_for_status()
        assert packages("desk") >= {"shorebirds", "woodland"}

        # A start by an agent that manages KT brings what is missing in the same way.
        # The address of this one is a folder that the desk does not have.
        fields = Tree(host.home / "meadow")
        _package(fields.root, "meadow", "lark")
        fields.commit()
        host.run("install", fields.root.as_uri())
        fields.root.rename(host.home / "moved")
        invited = server.post("/api/symbionts/invitations", {"at": server.url})
        [join] = re.findall(r"kt-link (join .*)", invited["text"])
        kt_link(agent, *join.split(), "--name", "Ada")
        task = ("with=@meadow/creatures/lark", "task=look around", "title=Looking")
        said = kt_link(agent, "call", "kt_start", "machine=desk", *task)
        assert "on desk. meadow was installed there" in said, said
        assert "meadow" in packages("desk")
        looking = said.split()[0]

        def answered() -> bool:
            page = f"/api/sessions/{looking}/creatures/Looking/history"
            return "Hello." in json.dumps(server.get(page)["events"])

        wait_until_sync(answered, what="the answer of the lark")
        server.http.delete(f"/api/sessions/active/{looking}").raise_for_status()

        # Into a session of this computer.
        body = {"config_path": kiln, "pwd": str(host.work)}
        here = server.post("/api/sessions/active/creature", body)
        there = {"config_path": found["path"], "pwd": str(desk.work)}
        made = server.post(
            "/api/sessions/active/creature", {**there, "on_node": "desk"}
        )
        sid, bay = here["session_id"], made["creatures"][0]["creature_id"]
        topology = f"/api/sessions/topology/{sid}"
        server.post(f"{topology}/channels", {"name": "team"})
        for direction in ("listen", "send"):
            joined = server.http.post(
                f"{topology}/merge/{made['session_id']}",
                params={"channel": "team", "creature": bay, "direction": direction},
            )
            joined.raise_for_status()
        now = server.get(f"/api/sessions/active/{sid}")
        assert {(c["name"], c["home_node"]) for c in now["creatures"]} == {
            ("kiln", "_host"),
            ("bay", "desk"),
        }
        [row] = server.get("/api/sessions/open", running="true")
        assert (row["node_id"], row["pwd"]) == ("_host", str(host.work))

        # Its answers go to the kiln, which knows it by its name.
        path = f"/api/sessions/wiring/{sid}/creatures/{bay}/outputs"
        server.post(path, {"to": "kiln", "with_content": True})
        chat = both.chat = Chat(server, sid)
        chat.say("Hi")

        def heard() -> str:
            page = f"/api/sessions/{sid}/creatures/kiln/history"
            return json.dumps(server.get(page)["events"])

        wait_until_sync(lambda: "Hello." in heard(), what="the answer at the kiln")
        assert "from bay]" in heard()

        gone = {"name": "shorebirds", "on_node": "desk"}
        [kept] = server.post("/api/registry/uninstall", gone)["notes"]
        assert str(desk.home / "kt" / "package-changes") in kept["text"]
        assert "shorebirds" not in packages("desk")

        # Without its machine the team is still the one session it was.
        both.worker.kill()
        wait_until_sync(lambda: not both.connected(), what="the desk to be away")
        parts = {sid, made["session_id"]}
        rows = server.get("/api/sessions/open")
        team = [row for row in rows if {row["runtime_id"], row["saved_name"]} & parts]
        assert [row["runtime_id"] for row in team] == [min(parts)]


def test_a_machine_started_again_has_its_session_and_repeats_nothing(tmp_path):
    slow = {"response": "".join(STEPS), "delay_per_chunk": 0.25}
    host, desk = Kt(tmp_path / "host", []), Kt(tmp_path / "desk", ["Hello.", slow])
    bay = SlowCreature(desk.home / "bay", "bay")
    bay.let_go()
    with _two_machines(host, desk) as both:
        server = both.server
        wait_until_sync(both.connected, what="the desk", timeout=90)
        made = server.post(
            "/api/sessions/active/creature",
            {"config_path": str(bay.folder), "pwd": str(desk.work), "on_node": "desk"},
        )
        chat = both.chat = Chat(server, made["session_id"])
        chat.say(ASKED[0])
        wait_until_sync(lambda: chat.shown() == ASKED[:2], what="Hello")
        chat.say(ASKED[2])

        def written() -> str:
            return (chat.page().get("live") or {}).get("text", "")

        wait_until_sync(lambda: STEPS[9] in written(), what="ten steps")

        both.worker.kill()
        wait_until_sync(lambda: not both.connected(), what="the desk to be away")
        bay.hold()
        both.worker = desk.start(*both._join)

        def runs() -> bool:
            rows = server.get("/api/sessions/open", running="true")
            return chat.session_id in [row["runtime_id"] for row in rows]

        def returning() -> list[str]:
            told = server.get("/api/lab/status").get("returning") or [{}]
            return told[0].get("sessions", [])

        # Until it runs again its machine is told to bring it back.
        wait_until_sync(bay.is_halfway, what="it to start", timeout=90)
        assert returning() == [chat.session_id]
        bay.let_go()
        wait_until_sync(
            lambda: both.connected() and runs() and not returning(),
            what="it",
            timeout=90,
        )
        # A new process says "Hello." to the first it is asked: nobody asked it yet.
        wait_until_sync(chat.shown, what="the talk")
        *asked, begun = chat.shown()
        assert asked == ASKED and begun.startswith("".join(STEPS[:4]))
        chat.say("Are you there?")
        wait_until_sync(
            lambda: chat.shown()[-2:] == ["Are you there?", "Hello."], what="an answer"
        )
        assert chat.shown().count("Hello.") == 2


@pytest.mark.skipif(sys.platform == "win32", reason="Windows sends no Ctrl+C there")
def test_ctrl_c_stops_a_machine_that_finds_no_host(tmp_path):
    desk = Kt(tmp_path / "desk", [])
    nobody = f"ws://127.0.0.1:{free_port()}"
    with desk.start("client", "--host", nobody, "--token", "any") as worker:
        # It says why there is no connection, once.
        wait_until_sync(lambda: "Ctrl+C" in worker.said(), what="a reason")
        worker.process.send_signal(signal.SIGINT)
        assert worker.process.wait(20) is not None
        assert "Traceback" not in worker.said()
