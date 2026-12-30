"""A creature becomes two: the life of a bud, from the middle of a turn to its return."""

import asyncio
import json
import os
import threading
from contextlib import closing
from pathlib import Path

import pytest

from kohakuterrarium import Terrarium, tool
from kohakuterrarium.core.config.types import AgentConfig, ToolConfigItem
from kohakuterrarium.errors import ConflictError, InvalidRequestError
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.deletion import delete_saved
from kohakuterrarium.studio.persistence.viewer.summary import build_summary_payload
from kohakuterrarium.studio.sessions.search.search import search_session_history
from kohakuterrarium.terrarium.budding.asked import BudAsked
from kohakuterrarium.terrarium.budding.bud import bud
from kohakuterrarium.terrarium.budding.copies import sweep
from kohakuterrarium.terrarium.budding.folder import birth_of, tidy
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

from tests.helpers.packages.git_tree import Tree
from tests.helpers.system.links import link_folder
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


def _config(name: str) -> AgentConfig:
    return AgentConfig(name=name, system_prompt=f"You are {name}.", tools=[])


async def _refuse(*_args, **_kwargs) -> None:
    raise RuntimeError("no room")


def _folder(creature) -> Path:
    return Path(creature.get_status()["pwd"])


def _of(creature) -> str | None:
    of = creature.get_status()["bud_of"]
    return of and of["name"]


async def test_a_bud_begins_in_a_running_turn_and_is_given_back(tmp_path):
    """The bud knows the past byte for byte, works in its own copy, survives a restart
    and hands over what it learned; the turn it was taken from never notices."""
    project = Tree(tmp_path / "project")
    project.commit(**{"a.txt": "one\n"})
    project.write("a.txt", "two\n")
    project.write("new.txt", "new\n")
    go_on = asyncio.Event()

    @tool
    async def slow(n: int) -> str:
        """Wait and say n."""
        if n == 2:
            await go_on.wait()
        return f"slow {n}"

    llm = ScriptedLLM(
        [
            ScriptEntry("first answer"),
            ScriptEntry("calling one", calls=[("slow", {"n": 1})]),
            ScriptEntry("calling two", calls=[("slow", {"n": 2})]),
            ScriptEntry("the bud answers", match="your half"),
            ScriptEntry("ann is done"),
            ScriptEntry("spare"),
        ]
    )
    sessions = tmp_path / "sessions"
    where = {"session_dir": str(sessions), "pwd": str(project.root)}
    async with Terrarium(**where) as engine:
        ann = await engine.add_creature(
            _config("ann"), llm=llm, io="none", tools=[slow]
        )
        otto = await engine.add_creature(
            _config("otto"),
            llm=ScriptedLLM(["heard"] * 9),
            io="none",
            graph=ann.graph_id,
        )
        await engine.add_channel(ann.graph_id, "team")
        await engine.connect(otto, ann, channel="team")
        await engine.wire_output(ann, "otto")
        await ann.agent.run("hello")
        turn = asyncio.create_task(ann.agent.run("go"))
        await wait_until(lambda: len(llm.call_log) == 3, what="the second call")

        bee = await engine.bud(ann, name="bee", task="your half")
        await wait_until(lambda: len(llm.call_log) == 4, what="the bud's request")
        asked, sent = llm.call_log[2], llm.call_log[3]
        assert json.dumps(sent[: len(asked)]) == json.dumps(asked)
        assert llm.tool_log[3] == llm.tool_log[2]
        assert not turn.done()
        go_on.set()
        assert (await turn).text.endswith("ann is done")
        # The original reads whom it stands beside, and not the task as its own.
        [told] = [m for m in llm.call_log[-1] if "your half" in str(m["content"])]
        assert "`bee` was asked, and you were not" in str(told["content"])

        assert "team" in bee.listen_channels
        assert engine.list_output_wiring(ann)
        assert not engine.list_output_wiring(bee)
        copy = _folder(bee)
        assert (copy / "a.txt").read_text() == "two\n"
        assert (copy / "new.txt").read_text() == "new\n"
        (copy / "new.txt").write_text("changed by bee\n")
        assert (project.root / "new.txt").read_text() == "new\n"
        with pytest.raises(ConflictError):
            await engine.bud(ann, name="otto")
        store = ann.agent.session_store
        await store.run(store.flush)
        saved = store.path

    again = ScriptedLLM(["what bee learned", *["thanks"] * 5])
    async with Terrarium(**where) as engine:
        await engine.adopt_session(saved, llm=again)
        here = {one.name: one for one in engine.list_creatures()}
        assert {name: _of(one) for name, one in here.items()} == {
            "ann": None,
            "otto": None,
            "bee": "ann",
        }
        assert _folder(here["bee"]) == copy
        # The session still belongs to the project it began in.
        meta = here["ann"].agent.session_store.meta
        assert Path(meta["pwd"]) == project.root
        (copy / "new.txt").write_text("new\n", newline="\n")
        with pytest.raises(InvalidRequestError):
            await engine.give_back(here["ann"])
        assert await engine.give_back(here["bee"]) is here["ann"]
        await wait_until(
            lambda: here["bee"].creature_id not in engine, what="the bud leaving"
        )
        await wait_until(
            lambda: any("what bee learned" in json.dumps(c) for c in again.call_log),
            what="the original reading it",
        )
    assert not copy.exists()
    assert project.git("branch", "--format=%(refname:short)").split() == ["main"]
    with closing(SessionStore.open_readonly(saved)) as record:
        said = json.dumps([one.get("content") for one in record.get_events("bee")])
    assert "your half" in said


async def test_the_copy_of_a_bud_goes_when_the_bud_leaves_for_good(
    tmp_path, monkeypatch
):
    """However a bud leaves, its copy goes unless it holds work; one that may come back
    finds its copy, and what an earlier run left behind is found later. The folder of KT
    has two names, as that of an Android app has."""
    (tmp_path / "data").mkdir()
    link_folder(home := tmp_path / "user", tmp_path / "data")
    monkeypatch.setenv("KT_CONFIG_DIR", str(home))
    project = Tree(tmp_path / "project")
    project.commit(**{"a.txt": "one\n"})
    project.write("open.txt", "not committed\n")
    remove = "group_remove_node"
    llm = ScriptedLLM(
        [
            ScriptEntry("hello"),
            ScriptEntry(calls=[(remove, {"creature_id": "read"})]),
            ScriptEntry(calls=[(remove, {"creature_id": "work"})]),
            *["fine"] * 9,
        ]
    )
    sessions, place = home / "sessions", home / "buds"
    where = {"session_dir": str(sessions), "pwd": str(project.root)}
    config = _config("ann")
    config.tools = [ToolConfigItem(name=remove)]

    def branches() -> set[str]:
        return set(project.git("branch", "--format=%(refname:short)").split())

    async with Terrarium(**where) as engine:
        ann = await engine.add_creature(config, llm=llm, io="none")
        await ann.agent.run("hello")
        buds = {
            name: await engine.bud(ann, name=name) for name in ("idle", "rest", "late")
        }
        for name in ("read", "work", "lead"):
            buds[name] = await bud(engine, ann, BudAsked(name=name), parent=ann)
        copies = {name: _folder(one) for name, one in buds.items()}
        assert branches() == {"main", *(f"kt/{name}" for name in buds)}

        await engine.remove_creature(buds["idle"])
        assert not copies["idle"].exists()

        # A creature that still works in the copy of a bud keeps it.
        helper = await engine.add_creature(
            _config("helper"),
            llm=ScriptedLLM(),
            io="none",
            graph=ann.graph_id,
            parent_creature_id=buds["lead"].creature_id,
            pwd=str(copies["lead"]),
        )
        await engine.remove_creature(buds["lead"])
        assert copies["lead"].exists()
        await engine.remove_creature(helper)
        assert not copies["lead"].exists()

        # A team that goes splits the graph; the session before that still names the buds.
        other = await engine.add_creature(
            _config("other"), llm=ScriptedLLM(), io="none", graph=ann.graph_id
        )
        below = await bud(engine, ann, BudAsked(name="below"), parent=other)
        await engine.remove_creature(other, subtree=True)
        assert not _folder(below).exists()

        (copies["work"] / "a.txt").write_text("work\n")
        await ann.agent.run("send them away")
        told = json.dumps(llm.call_log[-1])
        assert not copies["read"].exists() and copies["work"].exists()
        assert told.count("copies_that_stay") == 1
        assert "kt/work" in told and copies["work"].name in told
        assert branches() == {"main", "kt/work", "kt/rest", "kt/late"}
        store = ann.agent.session_store
        await store.run(store.flush)
        saved = Path(store.path)

    # A bud that comes back with its session finds its copy as it was.
    assert (copies["rest"] / "open.txt").read_text() == "not committed\n"
    for copy in (copies["rest"], copies["work"]):
        os.utime(copy / ".git", (0, 0))
    assert sweep(place, [sessions], pause=0) == 0
    async with Terrarium(**where) as engine:
        await engine.adopt_session(saved, llm=ScriptedLLM(["back"] * 3))
        here = {one.name: one for one in engine.list_creatures()}
        assert set(here) == {"ann", "rest", "late"}
        assert _folder(here["rest"]) == copies["rest"]

    # The user deletes the copies of a closed session: who comes back gets a new one.
    project.write("since.txt", "later\n")
    for name in ("rest", "late"):
        assert tidy(birth_of(copies[name])[0])
    async with Terrarium(**where) as engine:
        # A start that fails leaves no copy that nobody was told of.
        with pytest.MonkeyPatch.context() as broken:
            broken.setattr(engine, "attach_session", _refuse)
            with pytest.raises(RuntimeError, match="no room"):
                await engine.adopt_session(saved, llm=ScriptedLLM(["back"]))
        assert not copies["rest"].exists()
    again = ScriptedLLM(["back"] * 3)
    async with Terrarium(**where) as engine:
        await engine.adopt_session(saved, llm=again)
        rest = next(one for one in engine.list_creatures() if one.name == "rest")
        assert _folder(rest) == copies["rest"]
        assert (copies["rest"] / "since.txt").read_text() == "later\n"
        assert Path(rest.agent.session_store.meta["pwd"]) == project.root
        await rest.agent.run("go on")
        assert "was deleted while this session was closed" in json.dumps(again.call_log)
        assert rest.descent.own.branch in branches()

    # With the session go the copies of its buds, but not the work of one.
    delete_saved(saved.name.split(".")[0], sessions)
    await wait_until(
        lambda: all(one.name != "kt-bud-copies" for one in threading.enumerate()),
        what="the copies being looked at",
    )
    assert branches() == {"main", "kt/work"}
    assert [name for name, copy in copies.items() if copy.exists()] == ["work"]
    # Merged later, by hand, it is found by the next start of KT.
    git = object.__new__(Tree)
    git.root = copies["work"]
    git.git("commit", "-q", "-m", "work", "a.txt")
    project.git("merge", "-q", "kt/work")
    assert sweep(place, [sessions], pause=0) == 1
    assert not copies["work"].exists() and branches() == {"main"}

    # The last creature of a session works in the project again when that comes back.
    async with Terrarium(**where) as engine:
        ann = await engine.add_creature(_config("ann"), llm=ScriptedLLM(), io="none")
        await ann.agent.run("hello")
        last = await engine.bud(ann)
        await engine.remove_creature(ann)
        assert _folder(last).exists()
        await engine.remove_creature(last)
        assert not _folder(last).exists()


async def test_each_knows_the_way_of_the_other_and_the_original_what_was_taken(
    tmp_path,
):
    """Two versions of one thing: both hear both requests, and the first one, without
    being woken, what the user said to the work of its bud."""
    hands_in = [("ask", {"title": "Take the warm page?", "yes": "it is the page"})]
    llm = ScriptedLLM(
        [
            ScriptEntry("a list"),
            # Both hear both requests; each is told that only the other got its own.
            ScriptEntry("warm it is", match="`ann` was asked", calls=hands_in),
            ScriptEntry("calm it is", match="`bee` was asked"),
            ScriptEntry("handed in", match="`ann` was asked"),
            *["fine"] * 6,
        ]
    )
    where = {"session_dir": str(tmp_path / "s"), "pwd": str(tmp_path)}
    config = _config("ann")
    config.tools = [ToolConfigItem(name="ask")]
    async with Terrarium(**where) as engine:
        ann = await engine.add_creature(config, llm=llm, io="none")
        await ann.agent.run("a page")
        bee = await engine.bud(
            ann, name="bee", task="make it warm", word="make it calm"
        )
        desk = bee.agent.output_router.widgets.questions
        await wait_until(
            lambda: desk.open() and len(llm.call_log) >= 4, what="the card of the bud"
        )
        texts = [json.dumps(call) for call in llm.call_log[1:]]
        [warm] = [t for t in texts if "`ann` was asked, and you were not" in t][:1]
        [calm] = [t for t in texts if "`bee` was asked, and you were not" in t][:1]
        assert "make it calm" in warm and "make it warm" in calm

        await wait_until(
            lambda: not ann.agent.is_processing and not bee.agent.is_processing,
            what="both resting",
        )
        asked = len(llm.call_log)
        [card] = desk.open()
        router = bee.agent.output_router
        assert router.submit_reply_with_status(UIReply(card.id, "yes"))[0]
        await wait_until(lambda: len(llm.call_log) > asked, what="the bud reading it")
        await wait_until(lambda: not bee.agent.is_processing, what="the bud resting")
        assert "said yes to what your bud" not in json.dumps(llm.call_log[asked:])
        await ann.agent.run("go on")
        await ann.agent.run("and on")
        for call in llm.call_log[-2:]:
            assert json.dumps(call).count("said yes to what your bud `bee`") == 1


async def test_a_bud_whose_original_left_keeps_the_whole_past(tmp_path):
    """Search, a copy of the session and its resume still reach the shared part, once."""
    work = tmp_path / "work"
    work.mkdir()
    used = {"prompt_tokens": 100, "completion_tokens": 1}
    call = ("write", {"path": "b.txt", "content": "b"})
    writes = ScriptEntry("", calls=[call], usage=used)
    llm = ScriptedLLM(
        [
            ScriptEntry("answer", usage=used),
            writes,
            *[ScriptEntry("answer", usage=used)] * 9,
        ]
    )
    config = _config("ann")
    config.tools = [ToolConfigItem(name="write")]
    async with Terrarium(session_dir=str(tmp_path / "s"), pwd=str(work)) as engine:
        ann = await engine.add_creature(config, llm=llm, io="none")
        await ann.agent.run("the apple fell")
        await ann.agent.run("the banana grew")
        late = await engine.bud(ann, name="late", turn=1)
        bud = await engine.bud(ann, name="bee")
        assert _folder(bud).samefile(work)
        await late.agent.run("what do you know")
        assert "banana" not in json.dumps(llm.call_log[-1])
        changed = {one.name: one.agent.scratchpad.notes for one in (late, bud)}
        assert [len(notes.changed_files()) for notes in changed.values()] == [0, 1]
        await bud.agent.run("the cherry is mine")
        await ann.agent.run("ann alone: apple pie")
        await engine.remove_creature(late)
        await engine.remove_creature(ann)
        await bud.agent.run("after ann left")
        store = bud.agent.session_store
        await store.run(store.flush)
        saved = Path(store.path)
        # What the original paid for is no use of its buds.
        told = build_summary_payload(store, "s", None)["totals"]["tokens"]
        calls = len(llm.call_log)
        assert (told["prompt"], told["completion"]) == (100 * calls, calls)
        last = max(one["event_id"] for one in store.get_events("bee"))
        copied = tmp_path / "copy.kohakutr"
        store.fork(str(copied), at_event_id=last).close()

    for file in (saved, copied):
        found = await search_session_history(file, q="apple", mode="fts", agent="bee")
        texts = [one["content"] for one in found["results"]]
        assert len([text for text in texts if "the apple fell" in text]) == 1
        assert not [text for text in texts if "apple pie" in text]

    again = ScriptedLLM(["back"] * 3)
    async with Terrarium(session_dir=str(tmp_path / "s2"), pwd=str(work)) as engine:
        await engine.adopt_session(str(copied), llm=again)
        [one] = engine.list_creatures()
        await one.agent.run("who are you")
    knows = json.dumps(again.call_log[-1])
    assert all(word in knows for word in ("the apple fell", "the cherry is mine"))
    assert "apple pie" not in knows
