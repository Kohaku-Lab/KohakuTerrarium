"""E2E journey: a team at work is killed with everything it runs on, twice.

``writer`` is in the middle of an answer and ``painter`` in the turn of a Drive when a
message to the whole team arrives; ``napper`` has a job in the background and is paused
with that message and one of the user before it. All processes end at once. The next
server is ended in the same way as soon as the team is there again.

After that the paused one is still paused. Once it is resumed it knows of its lost job,
the message and what the user typed, each once. The writer reads its own half-written
answer and the message, once; the painter is given its Drive again and nothing beside it.
"""

from collections import Counter
from contextlib import closing

import pytest

import kohakuterrarium.session.unread_mail as unread_mail
from kohakuterrarium.session.output.text_buffer import cut_off_texts
from kohakuterrarium.session.store import SessionStore
from tests.e2e._kt import Kt, Server, free_port
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(300)

NAMES = ("lead", "writer", "painter", "napper")
NAP = 'python -c "import time; time.sleep(600)"'
LONG = {"response": "word " * 600, "delay_per_chunk": 0.3}
READ = frozenset({"slip", "inbound_message", "user_input", "user_input_injected"})


def _call(match: str, tool: str, **arguments) -> dict:
    return {"match": match, "calls": [[tool, arguments]]}


SCRIPT = [
    {"match": "GO writer", **LONG},
    *[{"match": "PAINT the shed", **LONG}] * 3,
    _call("GO napper", "bash", command=NAP, run_in_background=True),
    _call("GO pause", "group_control_node", creature_id="napper", action="pause"),
    _call("GO on", "group_control_node", creature_id="napper", action="resume"),
    _call("GO say", "send_channel", channel="room", message="HELLO all"),
    *["Noted."] * 40,
]


def _recipe(kt: Kt) -> str:
    folder = kt.home / "recipe"
    folder.mkdir()
    lines = ["terrarium:", "  name: team", "  creatures:"]
    for name in NAMES:
        (folder / name).mkdir()
        (folder / name / "config.yaml").write_text(
            f"name: {name}\nsystem_prompt: You help.\ntool_format: native\n"
            "tools:\n  - {name: bash, type: builtin}\n",
            encoding="utf-8",
        )
        rights = f"privileged: {str(name == 'lead').lower()}"
        lines.append(
            f"    - {{name: {name}, base_config: ./{name}, {rights}, "
            "channels: {listen: [room], can_send: [room]}}"
        )
    lines += ["  channels:", "    room: {description: all}", ""]
    (folder / "terrarium.yaml").write_text("\n".join(lines), encoding="utf-8")
    return str(folder)


def _team(server: Server) -> tuple[str, dict[str, dict]]:
    for row in server.get("/api/sessions/active"):
        members = server.get(f"/api/sessions/active/{row['session_id']}")["creatures"]
        return row["session_id"], {one["name"]: one for one in members}
    return "", {}


def _type(server: Server, name: str, text: str) -> None:
    session_id, found = _team(server)
    path = f"/api/sessions/{session_id}/creatures/{found[name]['creature_id']}/input"
    server.post(path, {"content": text, "event_id": text})


def _history(server: Server, name: str, stream: str = "snapshot") -> dict:
    session_id, found = _team(server)
    path = f"/api/sessions/{session_id}/creatures/{found[name]['creature_id']}/history"
    return server.get(path, stream=stream)


def _said(server: Server, name: str) -> str:
    rows = _history(server, name)["messages"]
    return " ".join(str(m["content"]) for m in rows if m["role"] == "assistant")


def _until(condition, what: str) -> None:
    wait_until_sync(condition, what=what, timeout=60, interval=0.2)


def _read(kt: Kt) -> dict[str, list[str]]:
    """Everything each member was given to read, from the session file."""
    (path,) = kt.sessions(".kohakutr")
    with closing(SessionStore.open_readonly(path)) as store:
        return {
            name: [
                str(row.get("slip_text") or row.get("content"))
                for row in store.get_events(name)
                if row["type"] in READ
            ]
            for name in NAMES
        }


def _waits(kt: Kt, name: str) -> bool:
    """Whether the message to all is on disk as one that ``name`` has not read."""
    (path,) = kt.sessions(".kohakutr")
    with closing(SessionStore.open_readonly(path)) as store:
        return "HELLO all" in str(unread_mail.left_unread(store, name))


def _listed(kt: Kt) -> list[str]:
    """Whom the file still names as having messages to read."""
    (path,) = kt.sessions(".kohakutr")
    with closing(SessionStore.open_readonly(path)) as store:
        return [name for name in NAMES if store.state.get(f"mail:{name}")]


def _half_written(kt: Kt) -> list[str]:
    """Whose answer is on disk as far as it got."""
    (path,) = kt.sessions(".kohakutr")
    with closing(SessionStore.open_readonly(path)) as store:
        return cut_off_texts(store)


def _to_go_on(server: Server) -> list[dict]:
    """What waits for the user since KT ended by force: one entry for each time."""
    [row] = server.get("/api/sessions/open")
    return row["cut_off"]


def test_a_team_that_is_killed_twice_loses_nothing_and_hears_it_once(tmp_path):
    kt = Kt(tmp_path / "home", SCRIPT)
    # A server brings back what it had itself.
    port = free_port()
    with kt.serve(port=port) as server:
        recipe = {"config_path": _recipe(kt), "pwd": str(kt.work), "name": "Team"}
        server.post("/api/sessions/active/terrariums", recipe)
        session_id, found = _team(server)
        _type(server, "napper", "GO napper")
        _until(lambda: "Noted." in _said(server, "napper"), "the nap")
        _type(server, "lead", "GO pause")
        _until(lambda: _team(server)[1]["napper"]["paused"], "the pause")
        drive = {
            "kind": "goal",
            "title": "Paint",
            "assignee_creature_id": found["painter"]["creature_id"],
            "spec": {"objective": "PAINT the shed", "autonomy": "manual"},
        }
        server.post(f"/api/sessions/{session_id}/drives", drive)
        _type(server, "writer", "GO writer")
        for name in ("writer", "painter"):
            written = lambda: "word word" in str(_history(server, name))
            _until(written, f"{name} to write")
        _type(server, "napper", "TYPED meanwhile")
        _type(server, "lead", "GO say")
        _until(lambda: _said(server, "lead").count("Noted.") == 2, "the message")
        for name in ("writer", "painter", "napper"):
            _until(lambda: _waits(kt, name), f"the message to wait for {name}")
        _until(lambda: "writer" in _half_written(kt), "the half answer on disk")
        kt.power_off()

    with kt.serve(port=port) as server:
        _until(lambda: _team(server)[1].keys() == set(NAMES), "the team")
        kt.power_off()

    with kt.serve(port=port) as server:
        _until(lambda: _team(server)[1].keys() == set(NAMES), "the team once more")
        _until(lambda: _to_go_on(server), "what was cut off")
        [cut] = _to_go_on(server)
        assert cut["creatures"] == ["writer"]
        assert "Noted." not in _said(server, "writer")
        session_id, _ = _team(server)
        server.post(f"/api/sessions/{session_id}/go-on", {"id": cut["id"]})
        _until(lambda: "Noted." in _said(server, "writer"), "the writer to go on")
        assert _to_go_on(server) == []
        assert _said(server, "writer").startswith("word word")
        told = lambda: "HELLO all" in str(_history(server, "painter", "events"))
        _until(told, "the painter to go on")
        assert _team(server)[1]["napper"]["paused"]
        assert _said(server, "napper").count("Noted.") == 1
        _type(server, "lead", "GO on")
        _until(lambda: _said(server, "napper").count("Noted.") > 1, "the napper")
        _type(server, "napper", "And now?")
        _until(lambda: "And now?" in str(_history(server, "napper")), "the answer")
        kt.power_off()

    # What was read long ago is not told again, and not looked for once more.
    with kt.serve(port=port) as server:
        _until(lambda: _team(server)[1].keys() == set(NAMES), "the team at last")
        _until(lambda: not _listed(kt), "what was read to be forgotten")
        _type(server, "napper", "Anything new?")
        _until(lambda: "Anything new?" in str(_history(server, "napper")), "a turn")
        kt.power_off()

    read = _read(kt)
    told = {name: Counter() for name in NAMES}
    for name, texts in read.items():
        for words in ("HELLO all", "TYPED meanwhile", "time.sleep(600)"):
            told[name][words] = sum(text.count(words) for text in texts)
    assert told["writer"]["HELLO all"] == 1
    assert told["painter"]["HELLO all"] == 1
    assert set(told["napper"].values()) == {1}, read["napper"]
    turns = [text for text in read["painter"] if "HELLO all" not in text]
    assert turns and all("PAINT the shed" in text for text in turns), turns
