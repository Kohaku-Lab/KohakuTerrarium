"""E2E journey: a creature that lives in ``kt serve`` works on another computer.

The other computer is a second home on this one: the pasted line runs there, in a shell
that knows nothing of KT, and calls the server at the address the user names. The model is scripted.

1. The user makes a line, the machine calls, and gets a name in the list of places.
2. A creature starts there. What it writes and runs is there, not here; the page reads the
   file, saves it, and the server's own disk has no file of that name.
3. Two more join: one works where the first does, one stays here, in a folder of here.
4. The other computer goes. The next command fails and leaves no trace on this one, and
   the conversation shows no file of there from this disk.
5. The line is pasted there anew: the creature has its computer again without a press, an
   open page is told so, and what failed is not run after all.
6. The creature is sent back to a folder here and works on, in the same conversation.
"""

import json
import os
import signal
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from websockets.sync.client import connect

from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

pytestmark = [
    pytest.mark.timeout(240),
    pytest.mark.skipif(
        sys.platform == "win32", reason="a creature works on Linux and macOS computers"
    ),
]


def _call(name: str, **args: str) -> str:
    given = "".join(f"@@{key}={value}\n" for key, value in args.items())
    return f"[/{name}]\n{given}[{name}/]"


SCRIPT = [
    _call("write", path="note.txt", content="written over there"),
    _call("bash", command="echo $HOME > home.txt; cat note.txt"),
    "First done.",
    _call("bash", command="echo lost > trace.txt"),
    "It is away.",
    _call("bash", command="echo back > trace.txt"),
    "Back here.",
]


def _creature(kt: Kt) -> str:
    folder = kt.home / "creatures" / "hand"
    folder.mkdir(parents=True)
    (folder / "config.yaml").write_text(
        "name: hand\nsystem_prompt: You work.\ntool_format: bracket\n"
        "tools:\n  - {name: bash, type: builtin}\n  - {name: write, type: builtin}\n",
        encoding="utf-8",
    )
    return str(folder)


def _page(server, session: str, creature: str):
    """The line of an open page to the creature."""
    address = f"ws://127.0.0.1:{server.port}/ws/sessions/{session}/creatures"
    return connect(f"{address}/{creature}/chat", proxy=None)


def _turn(server, session: str, creature: str, text: str) -> list[dict]:
    """Say something and give all that was shown until the creature was done."""
    frames = []
    with _page(server, session, creature) as chat:
        chat.send(json.dumps({"type": "input", "content": text}))
        while not frames or frames[-1].get("type") != "idle":
            frames.append(json.loads(chat.recv(timeout=60)))
    return frames


@contextmanager
def _lent(server, there: Path) -> Iterator[None]:
    """The shed calls ``server`` with a line of its own, until the block is left."""
    asked = {"name": "shed", "address": server.url}
    line = server.post("/api/places/calls", asked)["lines"][0]["line"]
    bare = {"HOME": str(there), "PATH": os.environ["PATH"]}
    shed = subprocess.Popen(
        ["sh", "-c", line], env=bare, cwd=there, start_new_session=True
    )
    try:
        _until_calling(server, ["shed"])
        yield
    finally:
        os.killpg(shed.pid, signal.SIGKILL)
        shed.wait(30)


def _until_calling(server, names: list[str]) -> None:
    wait_until_sync(
        lambda: server.get("/api/places")["callers"] == names,
        what=f"the machines that call to be {names}",
        timeout=90,
    )


def test_a_creature_works_on_a_machine_that_calls(tmp_path):
    kt = Kt(tmp_path / "server", SCRIPT)
    there = tmp_path / "shed"
    (there / "work").mkdir(parents=True)
    with kt.serve() as server:
        with _lent(server, there):
            server.post("/api/places", {"text": "called:shed", "name": "Shed"})
            started = server.post(
                "/api/sessions/active/creature",
                {
                    "config_path": _creature(kt),
                    "pwd": str(kt.work),
                    "works_at": "Shed:~/work",
                },
            )
            session = started["session_id"]
            creature = started["creatures"][0]["creature_id"]

            _turn(server, session, creature, "write and run")
            assert (there / "work" / "note.txt").read_text() == "written over there"
            assert (there / "work" / "home.txt").read_text().strip() == str(there)
            page = {"place": "called:shed", "path": str(there / "work" / "note.txt")}
            shown = server.http.get("/api/files/read", params=page)
            assert "over there" in shown.json()["content"]
            assert not list(kt.home.rglob("note.txt"))
            named = {
                "conversation": session,
                "speaker": started["creatures"][0]["name"],
                "path": page["path"],
            }
            assert "over there" in server.http.get("/api/files/raw", params=named).text
            # The page of a file there loads what lies beside it, and nothing from further up.
            (there / "up.txt").write_text("further up", encoding="utf-8")
            reader = {"session": session, "creature": named["speaker"]}
            key = server.post("/api/files/page-folder", {**reader, "folder": ""})["key"]
            beside = server.http.get(
                f"/api/files/beside/{key}/note.txt", headers={"Range": "bytes=8-"}
            )
            assert (beside.status_code, beside.text) == (206, "over there")
            up = {**reader, "path": "../up.txt", "within": ""}
            assert server.http.get("/api/files/raw", params=up).status_code == 403

            join = f"/api/sessions/active/{session}"
            for name, place in {"mate": "called:shed:~/work", "stays": ""}.items():
                member = {
                    "name": name,
                    "config_path": str(kt.home / "creatures" / "hand"),
                }
                said = {"works_at": place, "package_tools_here": False}
                server.post(f"{join}/creatures", member | said)
            team = {one["name"]: one for one in server.get(join)["creatures"]}
            assert team["mate"]["works_at"]["label"] == "shed"
            assert team["stays"]["works_at"] is None
            assert team["stays"]["pwd"] == str(kt.work)
            # Whoever removes the place is told whom that leaves without it.
            at_shed = server.get("/api/places/at", name="Shed")["creatures"]
            assert sorted(at_shed) == sorted([named["speaker"], "mate"])

        _until_calling(server, [])
        said = json.dumps(_turn(server, session, creature, "again"))
        assert "did not run" in said
        # The other home is on this disk, and a path of there is none of here all the same.
        answer = server.http.get("/api/files/raw", params=named)
        assert answer.status_code >= 400 and "over there" not in answer.text
        with _page(server, session, creature) as chat, _lent(server, there):
            told = {}
            while told.get("state") != "connected":
                frame = json.loads(chat.recv(timeout=60))
                if frame.get("activity_type") == "works_at":
                    told = frame["works_at"]
            wait_until_sync(
                lambda: {
                    one["works_at"]["state"]
                    for one in server.get(join)["creatures"]
                    if one["works_at"]
                }
                == {"connected"},
                what="who opens the session to read the same",
            )
        assert not list(tmp_path.rglob("trace.txt"))

        way = f"/api/sessions/{session}/creatures/{creature}/place"
        answer = server.http.put(way, json={"works_at": "", "folder": str(kt.work)})
        answer.raise_for_status()
        _turn(server, session, creature, "and here")
        assert (kt.work / "trace.txt").read_text().strip() == "back"
