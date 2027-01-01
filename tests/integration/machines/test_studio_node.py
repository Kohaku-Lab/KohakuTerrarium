"""Integration test for ``kohakuterrarium.studio.node`` — what a node does for Studio.

One session goes through its whole life twice: asked of a service on the same
machine, and asked over a link the way the API of a host asks a worker. The
answers must be the same. Every operation a node offers takes part, so a new
one that is not called here fails the test.
"""

import asyncio
import json
import re
import shutil
import time
from dataclasses import asdict
from pathlib import Path

import pytest
import yaml

from kohakuterrarium.browser.program.here import PROGRAM
from kohakuterrarium.computer.places import known
from kohakuterrarium.computer.places.known import known_places
from kohakuterrarium.computer.places.protocol import CAN_SET_UP, READY, Desk
from kohakuterrarium.computer.session import ComputerSession
from kohakuterrarium.core.given.played.converter.here import CONVERTER
from kohakuterrarium.llm.cost import no_cost
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.ui_owner import UICallContext
from kohakuterrarium.session.history import paging
from kohakuterrarium.session.machines.parts import PART_KEY
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.identity.module_defaults import (
    defaults_path,
    patch_defaults,
)
from kohakuterrarium.studio.node.sessions.changing.remaking import is_at_work
from kohakuterrarium.studio.sessions import index_hooks
from kohakuterrarium.studio.sessions.summary.record import read_summary
from kohakuterrarium.studio.setup.detect import logins
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.graph.ownership import kin_elsewhere
from kohakuterrarium.terrarium.service.node.registry import operation_names
from kohakuterrarium.terrarium.session.own_order import saved_order
from kohakuterrarium.utils.file.look import file_key
from kohakuterrarium.utils.file.text.change import text_change
from tests.helpers.computer.fake_computer import FakePlace
from tests.helpers.machines.node_link import node_under_test
from tests.helpers.waiting import wait_until

# A message too long for a page of the history, which then shows a part of it.
_LONG = "hello there " + "and so on " * 4_000


class _Counter(BasePlugin):
    name = "counter"

    def __init__(self):
        super().__init__()
        self.count = 0

    def ui_state(self, context=None):
        return {"count": self.count, "user": context.user_id}

    def ui_call(self, action, args):
        self.count += args["n"]
        return self.count


def _write_configs(root: Path) -> None:
    creature = {
        "name": "alice",
        "system_prompt": "You are alice.",
        "input": {"type": "none"},
        "output": {"type": "none"},
    }
    recipe = {
        "terrarium": {
            "name": "team",
            "channels": {"talk": {"description": "a channel"}},
            "creatures": [{"name": "rex", "system_prompt": "You are rex."}],
        }
    }
    for folder, name, data in (
        ("alice", "config.yaml", creature),
        ("team", "terrarium.yaml", recipe),
    ):
        (root / folder).mkdir(parents=True)
        (root / folder / name).write_text(yaml.safe_dump(data), encoding="utf-8")
    for folder in ("work", "elsewhere", "sessions"):
        (root / folder).mkdir()
    (root / "work" / "notes.txt").write_text("remember", encoding="utf-8")


class _Script:
    """Asks the node and keeps each answer, or the kind and text of the error."""

    def __init__(self, service, root: Path) -> None:
        self.service = service
        self.root = root
        self.answers: list[tuple[str, str]] = []
        self.asked: set[str] = set()

    async def ask(self, operation: str, /, **args):
        """Ask as the API does: a creature by its id, all else of the one node."""
        self.asked.add(operation)
        creature = (
            args.get("creature_id") if operation.startswith("creatures.") else None
        )
        where = {"creature": creature} if creature else {"node": self.node()}
        try:
            answer = await self.service.node_call(operation, args, **where)
        except Exception as exc:  # noqa: BLE001 - errors are part of the comparison
            self.answers.append(
                (operation, f"{type(exc).__name__}: {self._plain(str(exc))}")
            )
            return None
        told = self._plain(answer)
        if operation == "raising.faces":
            told = re.sub(r': "[\w-]+"', ': "<figure>"', told)
        if operation == "creatures.put_mcp_servers":
            # The server is being connected meanwhile: how far that is differs.
            told = re.sub(r'"(error|status)": "[^"]*"', r'"\1": "<by now>"', told)
        self.answers.append((operation, told))
        return answer

    def node(self) -> str:
        nodes = getattr(self.service, "connected_nodes", None)
        return nodes()[0] if nodes else self.service.files_node

    def _plain(self, answer) -> str:
        """The answer without what differs between any two runs: ids, times, folders, and
        whether a creature has already begun."""
        text = json.dumps(_in_order(answer), default=str, ensure_ascii=False)
        spellings = (str(self.root), file_key(self.root), self.root.as_posix())
        for spelling in spellings:
            text = text.replace(json.dumps(spelling)[1:-1], "<root>")
        text = re.sub(r'"(free|modified)": \d+', r'"\1": <number>', text)
        text = re.sub(r'"busy": (true|false)', '"busy": <either>', text)
        text = re.sub(r"\d{4}-\d\d-\d\d[T ][\d:.]+(\+00:00|Z)?", "<time>", text)
        # Each creature is given a figure at random.
        text = re.sub(r'"look": "[\w-]+"', '"look": "<figure>"', text)
        text = re.sub(
            r'"looks": \{[^}]*\}',
            lambda all_: re.sub(r': "[\w-]+"', ': "<figure>"', all_[0]),
            text,
        )
        text = re.sub(r"\b\d{9,}\.\d+\b|\b\d+\.\d+(e-\d+)?\b", "<number>", text)
        text = re.sub(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", "<id>", text)
        text = re.sub(r'"[\w-]{60,}=*"', '"<cursor>"', text)
        return re.sub(r"(?<![0-9a-z])[0-9a-f]{8,}(?![0-9a-z])", "<id>", text)


def _in_order(answer):
    """``answer`` with its keys sorted, those that hold a random id by what they name."""
    if isinstance(answer, (list, tuple)):
        return [_in_order(one) for one in answer]
    if not isinstance(answer, dict):
        return answer

    def place(entry):
        key = re.sub(r"[0-9a-f]{8,}", "", str(entry[0]))
        return key, json.dumps(entry[1], default=str) if key != str(entry[0]) else ""

    return dict(sorted(((k, _in_order(v)) for k, v in answer.items()), key=place))


async def _live_a_session(script: _Script, engine: Terrarium) -> None:
    ask, root = script.ask, script.root
    sessions = str(root / "sessions")
    await ask("audit.ask")
    started = await ask(
        "sessions.start_creature",
        config_path=str(root / "alice"),
        pwd=str(root / "work"),
        name="alice",
    )
    sid = started["session_id"]
    alice = started["creatures"][0]["creature_id"]
    engine.get_creature(alice).agent.plugins.register(_Counter())
    assert [t async for t in script.service.chat(alice, _LONG)]
    # The summary is written after the answer has been given.
    while not read_summary(engine._session_stores[sid]):
        await asyncio.sleep(0.01)
    await engine._session_stores[sid].run(engine._session_stores[sid].flush)

    # What is running, and where.
    await ask("sessions.get", session_id=sid)
    await ask("sessions.list")
    await ask("sessions.live_facts")
    assert await ask("sessions.at_work") == []
    await ask("sessions.records_sent", session_id=sid)
    assert await ask("sessions.bridges") == []
    await ask("sessions.path", name=sid)
    assert await ask("sessions.questions_since", name=sid) == {}
    await ask("sessions.decline_question", name=sid, question="gone")
    late = {"action": "submit", "values": {"text": "Blue"}, "ts": 1.0}
    assert not await ask("sessions.answer_question", name=sid, question="gone", **late)
    await ask("sessions.conversation_id", name=sid)
    assert await ask("creatures.go_on", creature_id=alice) is False
    assert await ask("creatures.outage", creature_id=alice) is False
    await ask("sessions.note_team", name=sid, members=[])
    await ask("creatures.require_input", creature_id=alice)
    await ask("creatures.mcp_connections")
    assert await ask("creatures.running_jobs") == 0
    assert await ask("creatures.left_running") == []
    assert await ask("creatures.end_left_running", left_id="gone") is None
    await ask("creatures.reload_credentials")

    # What it has said.
    last = await ask("sessions.last_said", name=sid, creature="alice", limit=20)
    assert last and len(last) <= 21
    index = await ask("sessions.history_index", name=sid)
    assert "alice" in index["targets"]
    page = {"stream": "events", "limit": 50}
    history = await ask("sessions.history_page", name=sid, target="alice", **page)
    asked = next(e for e in history["events"] if e["type"] == "user_message")
    assert asked["_history_truncated"]
    event = await ask("creatures.event", creature_id=alice, event_id=asked["event_id"])
    assert event["event"]["content"] == _LONG
    await ask("creatures.event", creature_id=alice, event_id=10_000)
    detail = await ask(
        "sessions.history_detail",
        name=sid,
        target="alice",
        stream="events",
        ref=asked["_history_detail"],
        history_id=history["history_page"]["history_id"],
    )
    assert detail["record"]["content"] == _LONG
    for view, args in (
        ("summary", {"agent": None}),
        ("tree", {}),
        ("export", {"format": "md", "agent": None}),
        ("nothing", {}),
    ):
        await ask("sessions.view", name=sid, view=view, args=args)
    messages = await ask("sessions.messages", name=sid, agent="alice")
    assert "hello there" in str(messages[0])
    assert await ask("sessions.prepare_search", name=sid, wait=20) == {}
    query = {"q": "hello", "mode": "fts", "k": 5, "agent": None}
    found = await ask(
        "sessions.search_history", name=sid, **query, types=["user"], tool=None
    )
    assert found["count"] >= 1
    status = await ask("sessions.search_status", name=sid)
    assert status["fts_blocks"] >= 1 and status["indexed"] is False
    path = await ask("sessions.path", name=sid)
    built = await ask("sessions.build_search_index", path=path, provider="none")
    assert built["agents"] == ["alice"]

    # What another machine recorded of it alone.
    part = await _recorded_elsewhere(engine._session_stores[sid], root / "part")
    await ask("sessions.bring_in", session_id=sid, path=str(part), staged=True)
    assert not part.parent.exists()
    whole = await ask("sessions.history_page", name=sid, target="alice", **page)
    [line] = [e for e in whole["events"] if e["type"] == "file_note"]
    assert (line["machine"], line["messages"], line["turn"]) == ("desk", 2, 2)
    told, *_ = await ask("sessions.messages", name=sid, agent="alice")
    texts = [str(one["content"]) for one in told]
    assert texts[texts.index("alone") + 1] == "I went on."

    # Its files, its sub-agents, its plugins.
    where = {"creature_id": alice, "path": "notes.txt", "private_closed": True}
    text = await ask("files.creature_text", **where)
    assert text["content"] == "remember"
    found = await ask("files.creature_find", **where, limit=None)
    assert Path(found["path"]) == root / "work" / "notes.txt"
    part = await ask("files.creature_part", **where, offset=2, size=9000, limit=None)
    assert part["data"] == b"member"
    outside = {**where, "path": "../alice/config.yaml"}
    await ask("files.creature_text", **outside)

    absent = {"session_id": sid, "name": "absent.png", "offset": 0, "size": 9000}
    await ask("files.session_part", **absent)

    # The files of its machine.
    closed = {"private_closed": True}
    folder, note = str(root / "work" / "new"), str(root / "work" / "new" / "a.txt")
    await ask("files.mkdir", path=folder, **closed)
    await ask("files.write", path=note, content="hello", **closed)
    await ask("files.read", path=note, **closed)
    await ask("files.part", path=note, offset=1, size=9000, **closed)
    await ask("files.rename", old_path=note, new_path=note + "2", **closed)
    found = await ask("files.find", root=folder, query="a.t", **closed)
    assert [one["name"] for one in found["children"]] == ["a.txt2"]
    tree = await ask("files.tree", root=folder, depth=1, **closed)
    assert [entry["name"] for entry in tree["children"]] == ["a.txt2"]
    assert (await ask("files.space", path=folder, **closed))["free"] > 0
    await ask("files.browse", path=folder, **closed)
    change = text_change(note + "2", "hi", "hello")
    taken = {"creature_id": alice, "changes": [change], "texts": {}, **closed}
    done = await ask("files.undo", **taken, again=False)
    assert done["done"] == [f"{change['id']}:0"]
    assert Path(note + "2").read_text(encoding="utf-8") == "hi"
    assert await ask("files.undone", creature_id=alice) == done["done"]
    await ask("files.delete", path=folder, **closed)
    assert not Path(folder).exists()
    await ask("files.read", path=note, **closed)
    child = {"creature_id": alice, "name": "explore", "job_id": None}
    await ask("creatures.read_subagent", **child, run=None)
    await ask("creatures.call", creature_id=alice, job_id="bash_nobody")
    await ask("creatures.message_subagent", **child, content="go on")
    caller = asdict(UICallContext(7, "", "plugin:counter", alice, True, False))
    await ask("owners.call", context=caller, action="add", args={"n": 3})
    assert await ask("owners.state", context=caller) == {"count": 3, "user": 7}

    # An input whose client is gone.
    place = {"session_id": sid, "creature_id": alice, "called": "alice"}
    asker = {"principal": "user:7", "is_operator": True}
    gone = {"type": "input_cancel", "event_id": "never sent"}
    await ask("attach.input", **place, authority=asker, frame=gone)

    # A line the user runs beside the conversation.
    line = {"creature_id": alice, "line_id": "line-one"}
    ran = await ask("attach.run_line", **line, line="echo from the user")
    assert ran["folder"] == str(root / "work")
    read = {**line, "after": 0}
    while (
        await script.service.node_call("attach.read_line", read, node=script.node())
    )["running"]:
        await asyncio.sleep(0.05)
    told = await ask("attach.read_line", **read)
    assert (told["code"], "from the user" in told["text"]) == (0, True)
    # The stop may arrive before its line, which is not started then.
    line["line_id"] = "another"
    assert await ask("attach.stop_line", **line) is False
    await ask("attach.run_line", **line, line="mkdir started")
    told = await ask("attach.read_line", **line, after=0)
    assert (told["running"], told["stopped"]) == (False, True)
    assert not (root / "work" / "started").exists()

    # When it wakes, and whether it asks before it changes something.
    rise = {"creature_id": alice, "name": "rise"}
    set_to = await ask(
        "creatures.set_time", **rise, when={"daily_at": "08:00"}, prompt="Rise."
    )
    assert set_to["when"] == "daily at 08:00"
    await ask("creatures.drop_time", **rise)
    tag = {"what": "tag", "which": "desk"}
    set_to = await ask("creatures.set_happening", **rise, when=tag, prompt="Rise.")
    assert (set_to["when"], set_to["at"]) == ("when tag desk", None)
    other = {"source": "phone", "what": "tag", "which": "door", "at": 1e9}
    assert await ask("creatures.happened", happening=other) == []
    await ask("creatures.drop_time", **rise)
    one = {"creature_id": alice, "settings": {"ask": False, "options": {}}}
    await ask("approvals.of_one", **one)
    for choice in ("ask", "free", "settings"):
        await ask("approvals.choose_for_one", **one, choice=choice)
    assert not (await ask("approvals.ended", creature_id=alice))["question"]
    assert not await ask("approvals.go_back", creature_id=alice, question="q")

    # Which model draws for it: it has no tool for that.
    one = {"creature_id": alice, "settings": {"model": "", "last_pictures": -1}}
    assert await ask("pictures.of_one", **one) == {"has": False}
    await ask("pictures.choose_for_one", **one, model="openai/gpt-image-2")

    # Which key its model uses first: the scripted model has none.
    one = {"creature_id": alice}
    assert (await ask("keys.of_one", **one))["keys"] == []
    assert (await ask("keys.choose_for_one", **one, key_id=""))["whose"] == "nobody"

    await _work_elsewhere(ask, root, alice)

    # What it leaves open.
    left_open = await ask("audit.look")
    free = next(found for found in left_open if found["id"] == "creatures.free")
    assert [item["creature"] for item in free["items"]] == [alice]
    assert await ask("audit.forget", creature_id=alice, tool="bash") is False

    # What it remembers.
    note = {"creature_id": alice, "name": "tea", "text": "green"}
    await ask("memory.write", **note, base="")
    await ask("memory.write", **{**note, "text": "black"}, base="")
    kept = await ask("memory.read", creature_id=alice)
    assert [(n["name"], n["text"]) for n in kept["notes"]] == [("tea", "green")]
    before = await ask("memory.earlier", creature_id=alice, name="tea")
    assert before == {"texts": []}
    await ask("memory.take_over", creature_id=alice, folder=str(root / "before"))
    assert "No kept notes" in script.answers[-1][1]
    shared = {"note": "cup", "text": "blue", "by": "user", "ts": 1.0}
    row = {**shared, "change_id": "team:c1:cup"}
    assert await ask("memory.team_join", graph_id=sid, rows=[row]) is True
    [held] = await ask("memory.team_read", graph_id=sid)
    assert (held["text"], held["after"]) == ("blue", [])
    found = (await ask("memory.read", creature_id=alice))["notes"]
    assert [(n["name"], n["where"]) for n in found] == [
        ("tea", "session"),
        ("cup", "team"),
    ]

    # Names and notes.
    await ask("sessions.set_title", name=sid, title="First talk")
    await ask("sessions.set_summary", name=sid, text="They said hello.")
    await ask("sessions.refresh_summary", name=sid)
    await ask("sessions.add_owner", name=sid, owner="7")
    renamed = await ask("sessions.rename", session_id=sid, name="Greeting")
    # In a team on several machines it is called like another part, until that is apart.
    await ask("sessions.name_chosen", session_id=sid)
    lent = {"name": "Harbour", "chosen": False, "source": "graph_far"}
    await ask("sessions.lend_name", session_id=sid, **lent)
    found = await ask("sessions.name_fact", session_id=sid)
    assert (found["name"], found["chosen"]) == ("Harbour", False)
    apart = {"session_id": sid, "apart_from": ["graph_far"]}
    assert await ask("sessions.own_name", **apart) == "Greeting"
    found = await ask("sessions.name_fact", session_id=sid)
    assert (found["name"], found["chosen"]) == ("Greeting", True)
    assert renamed["name"] == "Greeting"
    alone = await ask("sessions.team", name=sid)
    assert (Path(alone["path"]).is_file(), alone["team"]) == (True, {})

    # Who is in it. Who joins starts with the defaults of a new session.
    defaults = defaults_path().read_bytes()
    patch_defaults("plugin", "sandbox", {}, enabled=True)
    config = {"name": "bob", "config_data": {"name": "bob", "system_prompt": "hi"}}
    bob = await ask(
        "sessions.add_creature",
        session_id=sid,
        config={**config, "base_dir": str(root)},
    )
    await ask("sessions.rename_creature", creature_id=bob, name="bobby")
    await ask("sessions.rename_creature", creature_id=bob, name="Greeting")
    # The user's order of the creatures stays when that of the channels changes, and is saved.
    wanted = {"creatures": [bob, alice], "channels": ["plan"]}
    for kind, names in wanted.items():
        order = await ask("sessions.set_order", session_id=sid, changes={kind: names})
    assert order == wanted == saved_order(engine, sid)
    given = await ask("sessions.set_look", creature_id=bob, look="kohaku")
    assert given["look"] == engine.get_creature(bob).look == "kohaku"
    joined = await ask(
        "sessions.apply_recipe", session_id=sid, config_path=str(root / "team")
    )
    assert engine.get_creature(joined[0]).name == "rex"
    guarded = {
        one: engine.get_creature(one).agent.plugins.is_enabled("sandbox")
        for one in (alice, bob, joined[0])
    }
    assert guarded == {alice: False, bob: True, joined[0]: True}
    defaults_path().write_bytes(defaults)
    await engine.remove_creature(bob)

    decided = await ask("approvals.team_read", graph_id=sid)
    await ask("approvals.team_join", graph_id=sid, parts=[decided])

    # Nothing was left out of it, as nobody else made it.
    assert await ask("sessions.allow_parts", session_id=sid) == {"left_out": False}
    assert await ask("sessions.sealed_parts", said={}) == []
    assert await ask("sessions.use_all_parts", session_id=sid) == {"session_id": sid}

    # Another folder, a copy, another session, the end.
    move = {"name": sid, "session_dir": sessions}
    assert await ask("sessions.move_target", pwd=str(root / "elsewhere"))
    await ask("sessions.move", **move, pwd=str(root / "elsewhere"))
    assert Path(engine.get_creature(alice).agent.executor._working_dir) == (
        root / "elsewhere"
    )
    await ask("sessions.move", **move, pwd=str(root / "not there"))
    await ask("sessions.clear_move_error", name=sid)
    here = script.service
    copies = {"session_ids": [sid]}
    for change, delete, which, noted in (
        ("sessions.change_pearl", "sessions.delete_pearl", {"name": sid}, {}),
        (
            "sessions.change_saved_pearl",
            "sessions.delete_pearl_copies",
            copies,
            {"version_id": "v_deleted"},
        ),
    ):
        made = await here.make_pearl(alice, kind="doc", title="Plan", content="# Plan")
        pearl = {"creature": "alice", "pearl_id": made["pearl_id"]}
        first = made["pearls"][0]["versions"][0]["version_id"]
        own = {"based_on": first, "content": "# Mine"}
        changed = await ask(change, **which, **pearl, do="save", what=own)
        assert len(changed["pearls"][0]["versions"]) == 2
        await ask(delete, **which, **noted, **pearl)
        assert (await here.list_pearls(alice))["pearls"] == []
    chosen = {"creature_id": alice, "pwd": str(root / "elsewhere")}
    set_to = await ask("sessions.set_folder", **chosen, with_unused=True)
    assert Path(set_to["pwd"]) == root / "elsewhere"
    assert set_to["creatures"] == ["alice"]
    turn = {"agent": "alice", "turn": 1, "branch": None}
    assert await ask("sessions.turn_end", name=sid, **turn) >= asked["event_id"]
    assert await ask("sessions.last_event", name=sid) >= asked["event_id"]
    copy = await ask(
        "sessions.fork", name=sid, at_event_id=asked["event_id"], fork_name="copy"
    )
    assert Path(copy["path"]).is_file()
    team = await ask(
        "sessions.start_terrarium",
        config_path=str(root / "team"),
        pwd=str(root / "work"),
        name="second",
    )
    member = team["creatures"][0]["creature_id"]
    order = {"text": "Count the tiles.", "background_wait": 0}
    task = {"order": order, "authority": asker, "language": "en"}
    done = await ask("creatures.task", creature_id=member, **task)
    assert done["status"] == "ok"
    # What the group tools of another machine ask of this one.
    part = await ask("group.part", creature_id=member)
    assert member in {creature["creature_id"] for creature in part["creatures"]}
    assert await ask("group.part", graph_id="nowhere") is None
    letter = {"sender": "ivy", "from_guest": False, "message": "hello"}
    agent, posted = engine.get_creature(member).agent, []
    take = agent.post_event
    agent.post_event = lambda event, **rest: (posted.append(event), take(event, **rest))
    for _ in range(2):
        answer = await ask(
            "group.deliver", creature_id=member, message_id=f"m1-{root.name}", **letter
        )
        assert answer == ""
    assert [event.prompt_override for event in posted] == ["[direct from ivy] hello"]
    await ask("group.deliver", creature_id="nobody", message_id="m2", **letter)
    plan = {"graph_id": part["graph_id"], "name": "plan"}
    made = await ask("group.change", change="create_channel", args=plan)
    assert made == {"created": "plan"}
    await ask("group.change", change="delete_channel", args=plan)
    assert "plan" not in engine.get_graph(part["graph_id"]).channels
    # What a team says in its room, and what it settled there.
    room = {"graphs": [part["graph_id"]], "room": "talk"}
    sent = await script.service.send_channel_message(
        part["graph_id"], "talk", "Blue tiles", sender="human"
    )
    said = sent.message_id
    assert await ask("rooms.decide", **room, message_id=said, decided=True, at=1.0)
    assert [m["message_id"] for m in await ask("rooms.decisions", **room)] == [said]
    marks = await ask("rooms.team_read", graph_id=part["graph_id"])
    assert marks == {said: [True, 1.0]}
    # Taken away on another machine: before it was set here, later, and set again.
    for at, decided, left in ((0.5, False, [said]), (2, False, []), (3, True, [said])):
        marks = {said: [decided, at]}
        await ask("rooms.team_join", graph_id=part["graph_id"], marks=marks)
        kept = await ask("rooms.decisions", **room)
        assert [m["message_id"] for m in kept] == left
    # What another machine said last of when a channel is read holds here too.
    graph_id = part["graph_id"]
    for at, mode, holds in ((2.0, "named", "named"), (1.0, "everyone", "named")):
        channels = {"talk": {"mode": mode, "changed_at": at}}
        await ask("rooms.attention_join", graph_id=graph_id, channels=channels)
        kept = await ask("rooms.attention_read", graph_id=graph_id)
        assert kept["talk"]["mode"] == holds
    assert await ask("rooms.read_now", **room) == []
    assert await ask("rooms.stop", **room) == 0
    found = await ask("rooms.find", **room, words="tiles", limit=5)
    assert [m["message_id"] for m in found["messages"]] == [said]
    await ask("rooms.read", **room, message_id=said)
    assert await ask("rooms.stop", **room) == 0
    states = await ask("rooms.states")
    assert states[part["graph_id"]]["talk"]["decisions"] == 1
    # A creator on another machine, then again none.
    await ask(
        "group.change",
        change="adopt",
        args={"creature_id": member, "parent_id": "lead-elsewhere"},
    )
    assert engine.get_creature(member).parent_creature_id == "lead-elsewhere"
    # What stands in a channel before a creature here joins it, and the money of a team.
    row = {
        "sender": "ivy",
        "content": "Which tiles?",
        "message_id": "m-early",
        "ts": time.time(),
    }
    plan = {"graph_id": part["graph_id"], "name": "early"}
    await ask("group.change", change="create_channel", args=plan)
    joins = {"creature_id": member, "channel": "early"}
    await ask("group.earlier", **joins, rows=[row], task_follows=False)
    here = engine.get_creature(member)
    await engine.connect(member, member, channel="early")
    await wait_until(
        lambda: "Which tiles?" in str(here.agent.controller.conversation.to_messages())
        or any("Which tiles?" in str(one.prompt_override) for one in posted)
    )
    gone = {"rex_old": {**no_cost(), "name": "rex", "cost_usd": 1.5}}
    spent = {"to": member, "word": "gone", "value": gone}
    assert await ask("group.money", **spent) is True
    assert await ask("group.money", **{**spent, "to": "nobody"}) is False
    assert await ask("group.allow_more", to="nobody", held=member) is False
    assert await ask("group.models") == [], "no provider has a key"
    near = {"machines": ["w2"], "creator": "lead", "has_team": False}
    await ask("group.kin", kin={member: near})
    assert kin_elsewhere(engine, member) == near
    await ask("group.kin", kin={})
    assert kin_elsewhere(engine, member) == {}
    await ask(
        "group.change", change="adopt", args={"creature_id": member, "parent_id": None}
    )
    await ask("group.change", change="shutdown", args={})
    listed = await ask(
        "group.drives",
        tool="group_drive",
        args={"action": "list"},
        caller_id=member,
        graph_id=part["graph_id"],
        parts=[{**part, "machine": "w1"}],
    )
    assert listed is None or listed["error"] is None
    # The programs of this machine that can work in a team; one it does not know.
    assert await ask("programs.look", lang="en")
    await ask("programs.prepare", program="other", lang="en", may_install=False)
    left = await ask("plans.usage", provider="nobody")
    assert left == {"status": "no_data", "windows": []}
    spent = await ask("plans.use_reset_card", provider="nobody", card="week:DIRECT:1")
    assert spent == {"outcome": "gone"}
    # This process is no worker, so there is nothing to start at a login.
    no_worker = {"supported": False, "on": False, "gone": ""}
    assert await ask("login.state") == no_worker
    assert await ask("login.switch", on=True) == no_worker
    await ask("login.renew_token", token="next")
    graph = engine.get_graph(team["session_id"])
    members = [engine.get_creature(one) for one in graph.creature_ids]
    await wait_until(lambda: not any(is_at_work(one) for one in members))
    # What was given to a creature in the session stays with it.
    [first, *_] = members
    server = {"name": "notes", "command": "no-such-program"}
    await ask(
        "creatures.put_mcp_servers",
        creature_id=first.creature_id,
        servers=[{**server, "env": {"NOTES": "key"}}],
    )
    await ask("sessions.reread", session_id=team["session_id"])
    of = {"creature_id": first.creature_id, "name": "notes"}
    entry = await ask("creatures.mcp_entry", **of, whose="creature")
    assert entry["env"] == {"NOTES": "key"}
    left = await ask("creatures.take_mcp_server", **of)
    assert left == {"servers": []}
    # The part of the team on another machine has one for the session, and gives it up.
    here = {"graph_id": first.graph_id}
    row = {**server, "added_here": "session", "shared_id": "s1", "enabled": False}
    for now, whence in (({"shared_at": 1.0}, "session"), ({"gone": True}, None)):
        rows = [{**row, "shared_at": 2.0, **now}]
        assert await ask("team.mcp_join", **here, rows=rows) is True
        assert await ask("team.mcp_read", **here) == rows
        assert await ask("team.mcp_join", **here, rows=rows) is False
        found = (await ask("creatures.look_for_mcp", **of))["servers"]
        assert [one["source"] for one in found] == ([whence] if whence else [])
    # Those of a project on this machine; what they are given is not told.
    shop = {"node": "", "path": str(Path.home())}
    await ask("projects.put_mcp", **shop, servers=[{**server, "env": {"A": "key"}}])
    for enabled in (False, True):
        await ask("projects.switch_mcp", **shop, name="notes", enabled=enabled)
        [row] = await ask("projects.list_mcp", **shop)
        said = {"name": "notes", "about": "no-such-program", "source": "project"}
        assert row == {**said, "enabled": enabled}
    await ask("projects.take_mcp", **shop, name="notes")
    assert await ask("projects.list_mcp", **shop) == []
    place = await ask("creatures.mcp_place", creature_id=first.creature_id)
    assert (place["place"], Path(place["folder"]).is_dir()) == ("", True)
    await _raise_creatures(ask, script, engine, team["session_id"])
    await _become_two(ask, engine, alice)
    await ask("sessions.stop", session_id=team["session_id"])
    path = str(engine._session_stores[sid].path)
    # Who deletes a session hears that it runs, and stops it.
    assert await ask("sessions.let_go", paths=[path]) == [sid]
    await ask("sessions.stop", session_id=sid, end_conversation=True)
    await ask("sessions.stop", session_id=sid)
    await ask("sessions.path", name=sid)
    assert engine.list_graphs() == []
    place = await _use_a_computer(ask, sid)
    await _set_up_the_browser(ask)
    await _set_up_the_converter(ask)
    kept = await ask("sessions.saved_files", session_ids=[sid])
    await ask("sessions.delete_saved", session_ids=[sid], artifacts=True)
    assert await ask("sessions.path", name=sid) is None
    assert kept == {"files": 0, "bytes": 0, "desks": 1}
    assert await place.desks() == []
    assert index_hooks.registry().keys().isdisjoint({sid, team["session_id"]})


async def _raise_creatures(
    ask, script: _Script, engine: Terrarium, session_id: str
) -> None:
    """Keep the team of the session, make a creature of its member and raise that."""
    own, running = str(script.root / "own"), set(engine._session_stores)
    where = {"session_id": session_id, "workspace": own}
    assert (await ask("raising.team_of", **where))["there"] is False
    assert await ask("raising.save_team", **where, name="crew")
    await ask("raising.save_team", **where, name="crew")
    [member] = engine.get_graph(session_id).creature_ids
    made = await ask("raising.creature_from", **where, creature_id=member)
    folder = Path(own) / "creatures" / made["name"]
    at = {"folder": str(folder), "workspace": own, "works_in": ""}

    config = yaml.safe_load((folder / "config.yaml").read_text(encoding="utf-8"))
    daily = {"type": "schedule", "options": {"daily_at": "08:00"}, "prompt": "Rise."}
    text = yaml.safe_dump(config | {"triggers": [daily], "look": "jade"})
    (folder / "config.yaml").write_text(text, encoding="utf-8")

    await ask("raising.before", at=at)
    await ask("raising.begun", at=at, wish="A bird that sings")
    assert await ask("raising.load_saved", path=str(folder / "none.kohakutr")) is False
    [due] = (await ask("raising.open", at=at, kind="trial"))["trial"]["wakes"]
    await ask("raising.wake", at=at, trigger=due["id"])
    look = "raising.look", {"at": at}
    while (await script.service.node_call(*look, node=script.node()))["trial"]["busy"]:
        await asyncio.sleep(0.01)
    keeper = (await ask("raising.open", at=at, kind="keeper"))["keeper"]
    prompt = folder / "prompts" / "system.md"
    before = prompt.read_text(encoding="utf-8")
    async for _ in script.service.chat(keeper["creature_id"], "Hi"):
        prompt.write_text("You are a bird.", encoding="utf-8")
    while (await script.service.node_call(*look, node=script.node()))["keeper"]["busy"]:
        await asyncio.sleep(0.01)
    assert await ask("raising.before", at=at)
    assert set(await ask("raising.faces", ref=str(folder))) == {""}
    shown = await ask("raising.looks", creatures=str(folder.parent))
    # A copy is shown like it at once, and what is given away names its picture.
    twin = shutil.copytree(folder, folder.parent / "twin")
    for one in (folder, twin):
        config = yaml.safe_load((one / "config.yaml").read_text(encoding="utf-8"))
        config.pop("look", None)
        (one / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    await ask("raising.copied", source=str(folder), copy=str(twin))
    looks = await ask("raising.looks", creatures=str(folder.parent))
    assert looks[twin.name] == looks[folder.name] == shown[folder.name] == "jade"
    gift = shutil.copytree(folder, script.root / "gift" / folder.name)
    source, gifts = str(folder.parent), str(gift.parent)
    await ask("raising.given", source=source, given=gifts)
    config = yaml.safe_load((gift / "config.yaml").read_text(encoding="utf-8"))
    assert config["look"] == "jade"
    # A picture chosen where a copy of it runs is its own too.
    ref = str(folder)
    await ask("raising.went_out", ref=ref, folder="sent-1")
    there = {"place": "/there/sent-1", "name": folder.name}
    await ask("raising.picked_there", **there, look="ruby")
    assert await ask("raising.faces", ref=ref) == {"": "ruby"}
    shutil.rmtree(twin)
    marks = await ask("raising.marks", creatures=str(folder.parent))
    assert folder.name not in marks
    await ask("raising.restore", at=at, files=["prompts/system.md"])
    assert prompt.read_text(encoding="utf-8") == before
    kept = (await ask("raising.generations", at=at))["generations"]
    assert [one["by"] for one in kept] == ["keeper", "hand"]
    first = kept[-1]["id"]
    changed = await ask("raising.changed", at=at, generation=first, since="")
    assert changed["now"]["id"] == first
    await ask("raising.show", at=at, what="files")
    paired = await ask("raising.compare", at=at, left=kept[0]["id"], right="")
    assert len(paired["compared"]["sides"]) == 2
    await ask("raising.say_to_both", at=at, messages=["Hi"])
    assert (await ask("raising.end_comparison", at=at))["compared"] is None
    await ask("raising.go_back", at=at, generation=first)
    assert prompt.read_text(encoding="utf-8") == before
    given = await ask("raising.give", at=at, values={"KT_NOBODY_ASKED": "x"})
    assert given["needs"] == []
    elsewhere = str(script.root / "elsewhere")
    moved = await ask("raising.work_in", at=at, folder=elsewhere)
    assert moved["trial"]["works_in"] == elsewhere
    await ask("raising.skills", at=at)
    read = {"path": str(folder / "config.yaml")}
    await ask("raising.use_tool", at=at, tool="read", args=read)
    assert (await ask("raising.sizes", at=at))["loaded"]
    assert (await ask("raising.tool", at=at, tool="memory"))["description"]
    skill = folder / "prompts" / "skills" / "sing" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text(
        "---\nname: sing\ndescription: Sing.\n---\nLa.\n", encoding="utf-8"
    )
    one = {"at": at, "kind": "skill", "name": "sing"}
    assert (await ask("raising.part", **one))["body"].strip() == "La."
    written = {"description": "Sing.", "body": "La, la."}
    assert (await ask("raising.write_part", **one, change=written))["body"] == "La, la."
    assert "La, la." in skill.read_text(encoding="utf-8")
    # One more makes a team of it, and it is one again without that one.
    for name, ends in (
        ("owl", ("raising.remove_creature", {"name": "owl"})),
        ("jay", ("raising.back_to_one", {"as_before": False})),
    ):
        crew = await ask("raising.add_creature", at=at, name=name)
        team = {**at, "folder": crew["folder"]}
        members = (await ask("raising.team", at=team))["members"]
        assert name in [one["name"] for one in members] and len(members) == 2
        operation, args = ends
        assert (await ask(operation, at=team, **args))["folder"] == at["folder"]
    assert await ask("raising.start_over", at=at, kind="trial")
    assert await ask("raising.rename", at=at, name="wren")
    assert await ask("raising.look", at=at) == {"moved_to": "wren"}
    at["folder"] = str(folder.with_name("wren"))
    assert (await ask("raising.look", at=at))["keeper"]["session_id"]
    looks = (await ask("raising.look", at=at))["looks"]
    known = await ask("raising.forget", at=at)
    await ask("raising.remember", at=at, known=known)
    assert (await ask("raising.look", at=at))["looks"] == looks
    await ask("raising.forget", at=at)
    assert set(engine._session_stores) == running


async def _become_two(ask, engine: Terrarium, creature: str) -> None:
    """Make a bud of a creature, and have it give back what it learned."""
    assert (await ask("sessions.bud_before", creature_id=creature))["cannot"] == ""
    bud = await ask("sessions.bud", creature_id=creature, task="Look around")
    two = [engine.get_creature(one) for one in (creature, bud["creature_id"])]
    await wait_until(lambda: not any(is_at_work(one) for one in two))
    await ask("sessions.give_back", creature_id=bud["creature_id"])
    await wait_until(lambda: bud["creature_id"] not in engine, timeout=20)
    # It worked in the same folder: no copy of a project stays.
    gone = [bud["creature_id"]]
    assert await ask("sessions.copies_left", creature_ids=gone) == []
    await wait_until(lambda: not is_at_work(two[0]))


async def _recorded_elsewhere(store: SessionStore, folder: Path) -> Path:
    """The file of a machine that had the session of ``store`` and one more turn."""
    folder.mkdir()
    part = SessionStore(folder / "part.kohakutr")
    part.init_meta("of-desk", "agent", "", "/on/desk", ["alice"])
    part.meta[PART_KEY] = {"session_id": store.session_id, "machine": "desk"}
    for event in await store.run(store.get_events, "alice"):
        part.append_event("alice", event["type"], dict(event))
    said = (("user_message", "alone"), ("text_chunk", "I went on."))
    for kind, text in said:
        part.append_event(
            "alice",
            kind,
            {"content": text},
            turn_index=2,
            branch_id=1,
            parent_branch_path=[(1, 1)],
        )
    part.close()
    return Path(part.path)


async def _work_elsewhere(ask, root: Path, creature: str) -> None:
    """Ask for places that do not answer, and work on in a folder of here."""
    assert await ask("places.account") == ""
    assert await ask("places.callers") == []
    assert await ask("places.let_go", name="shed") == []
    for text, code in (("called:shed", "not_calling"), ("container:tank", "no_docker")):
        told = await ask("places.check", text=text)
        assert (told["ok"], told["reason"]["code"]) == (False, code)
    told = await ask("places.know_host", text="ada@garden.example", key="SHA256:x")
    assert told["reason"]["code"] == "no_list"
    assert (await ask("places.containers"))["code"] == "no_docker"
    await ask("places.new_container", image="")
    await ask("places.clean", text="called:shed")
    page = {"do": "read", "given": {"path": "/note"}}
    await ask("place.files", place="called:shed", **page)
    assert await ask("places.package_tools", config_path=str(root / "alice")) == []
    one = {"creature_id": creature}
    await ask("places.work_at", **one, works_at="called:shed")
    here = await ask("places.work_at", **one, works_at="", folder=str(root / "work"))
    assert here == {"works_at": None, "pwd": str(root / "work")}
    await ask("places.again", **one)
    assert await ask("places.let_package_tools", **one, allowed=True)


_which = shutil.which


def _without_docker(name: str, *args, **given) -> str | None:
    return None if name == "docker" else _which(name, *args, **given)


async def _use_a_computer(ask, sid: str) -> FakePlace:
    """Choose a place, set it up and leave the session one desk in it."""
    place = known_places()["fake.desk"]
    await ask("computer.clear", place=place.id)
    before = await ask("computer.settings")
    assert (before["places"], before["known"][0]["status"]) == ([], CAN_SET_UP)
    chosen = await ask("computer.save", values={"places": [place.id]})
    assert chosen["known"][0]["chosen"] is True
    await ask("computer.set_up", place=place.id)
    assert (await ask("computer.settings"))["known"][0]["status"] == READY
    await ask("computer.set_up", place="nowhere")
    # This place has none; it answers so on both ways.
    await ask("computer.control", place=place.id, name="sound", value=True)
    assert await ask("computer.licences", place=place.id) == []
    for creature in ("alice", "bob"):
        await ComputerSession(place, Desk(sid, creature)).look()
    desks = await ask("computer.desks")
    assert {desk["creature"] for desk in desks} == {"alice", "bob"}
    (bobs,) = (desk["id"] for desk in desks if desk["creature"] == "bob")
    await ask("computer.delete_desk", place=place.id, desk=bobs)
    assert [desk.creature for desk in await place.desks()] == ["alice"]
    await ask("computer.save", values={"places": []})
    return place


async def _set_up_the_browser(ask) -> None:
    """Turn the browser on and off on a computer that has none."""
    before = await ask("browser.settings")
    assert not before["open"] and not before["program"]["there"]
    assert (await ask("browser.save", open=True))["open"] is True
    await ask("browser.set_up", chromium=True)
    for refused in ("browser.sign_in", "browser.use"):
        args = {"program": "chrome"} if refused == "browser.use" else {}
        assert await ask(refused, **args) is None
    await ask("browser.signed_in")
    assert (await ask("browser.empty"))["logins"]["used"] is False
    await ask("browser.remove")
    assert (await ask("browser.save", open=False))["open"] is False


async def _set_up_the_converter(ask) -> None:
    """Fetch and delete what opens sounds and videos; an installed one stays."""
    before = await ask("media.settings")
    assert not before["has_fetched"]
    assert await ask("media.set_up") == before
    assert await ask("media.remove") == before


async def _fetch_nothing(chromium: bool = False) -> None:
    """In place of a download."""


def _own(name: str) -> bool:
    """Whether only the host asks this, of its own process (test_node_process.py)."""
    own = ("gems.", "manage.", "node.", "symbionts.", "tutorial.")
    return name.startswith(own) or name in {
        "package.call",
        "sessions.bring_one_back",
        "sessions.brought_back",
        "sessions.came_back",
        "sessions.resume",
    }


@pytest.mark.timeout(240)
class TestStudioNodeIntegration:
    async def test_a_session_answers_the_same_here_and_over_a_link(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(paging, "MAX_PAGE_BYTES", 20_000)
        monkeypatch.setattr(known, "_PLACES", {"fake.desk": FakePlace()})
        monkeypatch.setattr(PROGRAM, "path_of", lambda name: None)
        monkeypatch.setattr(logins, "signed_in", lambda _program: False)
        monkeypatch.setattr(PROGRAM, "set_up", _fetch_nothing)
        monkeypatch.setattr(CONVERTER, "set_up", _fetch_nothing)
        monkeypatch.setattr(shutil, "which", _without_docker)
        # A user whose ssh keeps no list of servers: none is asked for its key.
        ssh = tmp_path / "ssh_config"
        ssh.write_text("Host *\n  UserKnownHostsFile none\n", encoding="utf-8")
        monkeypatch.setenv("KT_SSH_CONFIG", str(ssh))
        scripts = {}
        for way in ("local", "cluster"):
            root = tmp_path / way
            _write_configs(root)
            monkeypatch.setenv("KT_SESSION_DIR", str(root / "sessions"))
            engine = Terrarium(session_dir=str(root / "sessions"))
            async with node_under_test(engine, way) as node:
                scripts[way] = _Script(node.service, root)
                await _live_a_session(scripts[way], engine)
        here, linked = scripts["local"], scripts["cluster"]
        assert here.asked == {name for name in operation_names() if not _own(name)}
        assert [
            (name, mine, theirs)
            for (name, mine), (_, theirs) in zip(
                here.answers, linked.answers, strict=True
            )
            if mine != theirs
        ] == []
