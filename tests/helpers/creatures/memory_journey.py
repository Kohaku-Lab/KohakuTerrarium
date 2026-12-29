"""A creature's notes through compaction, edits, branches, the user and resume."""

import json
import shutil
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.user_commands.clear import ClearCommand
from kohakuterrarium.builtins.user_commands.memory import MemoryCommand
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.memory.model import USER
from kohakuterrarium.core.memory.render import AFTER_SUMMARY, END, PLAIN
from kohakuterrarium.core.memory.saved import restore_scratchpad
from kohakuterrarium.core.memory.store import notes_of
from kohakuterrarium.core.scratchpad import Scratchpad
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.modules.plugin import PluginContext
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.session.history.conversation_log import read_conversation
from kohakuterrarium.session.conversation.older.tagging import replayed_messages_for
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

SUMMARY = "SUMMARY-FROM-SCRIPT"
KEY = "sk-" + "a1B2" * 8


class NativeNotesLLM(ScriptedLLM):
    """Turns a scripted ``CALL {json}`` into a native call of the notes tool."""

    provider_name = "scripted"
    last_tool_calls = ()
    during = None

    async def chat(self, messages, **kwargs):
        text = "".join([part async for part in super().chat(messages, **kwargs)])
        self.last_tool_calls = []
        if self.during is not None:
            self.during()
            self.during = None
        if text.startswith("CALL "):
            args = json.loads(text[5:])
            self.last_tool_calls = [
                NativeToolCall(
                    id=f"n{self.call_count}",
                    name=args.pop("tool", "memory"),
                    arguments=json.dumps(args),
                )
            ]
        else:
            yield text


def _native(**args: str) -> str:
    return "CALL " + json.dumps(args)


def _bracket(content: str = "", **args: str) -> str:
    lines = "".join(f"@@{key}={value}\n" for key, value in args.items())
    return f"[/memory]\n{lines}{content}\n[memory/]"


def _texts(agent: Any) -> dict[str, str]:
    return {name: note.text for name, note in notes_of(agent).current().items()}


def _request(llm: ScriptedLLM) -> str:
    return json.dumps(llm.call_log[-1][1:], default=str, ensure_ascii=False)


async def _compact(agent: Any, summaries: ScriptedLLM) -> str:
    manager = agent.compact_manager
    manager._llm = summaries
    manager._last_compact_time = 0
    assert manager.trigger_compact()
    await manager.wait_for_current()
    (summary,) = [
        message.content
        for message in agent.controller.conversation.get_messages()
        if SUMMARY in str(message.content)
    ]
    return summary


def _rebuilt(agent: Any) -> Conversation:
    """The conversation as the event log alone gives it."""
    conversation = Conversation()
    for message in replayed_messages_for(agent.session_store, "keeper"):
        conversation.append(**message)
    return conversation


def _say(llm: ScriptedLLM, *answers: str) -> None:
    """Let the model answer with ``answers`` from its next call on."""
    done = [ScriptEntry("ok")] * llm.call_count
    llm.script = [*done, *map(ScriptEntry, answers)]


async def _exercise_slips(
    agent: Any, creature: Any, llm: ScriptedLLM, call: Any
) -> None:
    """The user changes notes between turns, during a turn, and after a clear."""
    notes = notes_of(agent)
    said = "The user changed your memory"

    def placed() -> list[dict]:
        events = agent.session_store.get_events("keeper")
        return [event for event in events if event["type"] == "slip"]

    # Before the next message, once, and in every later request at that place.
    change = notes.write("wish", "LONGER", USER)
    earlier = len(placed())
    _say(llm, "read", "read anew", "again")
    await creature.run("turn A", timeout=30)
    assert str(llm.last_messages[-1]["content"]).startswith(f"[{said}")
    assert str(llm.last_messages[-1]["content"]).endswith("turn A")
    first = llm.last_messages
    # A new answer to the same message: the model reads the same request.
    await agent.regenerate_last_response()
    assert llm.last_messages == first and notes.has_seen(change)
    await creature.run("turn B", timeout=30)
    assert llm.last_messages[: len(first)] == first
    assert _request(llm).count("LONGER") == 1
    changes = [event["meta"]["changes"] for event in placed()[earlier:]]
    assert changes == [[change.id]] * 2
    rebuilt = _rebuilt(agent).to_messages(slips=True)
    assert rebuilt[-4:-1] == llm.last_messages[-3:]

    # While a tool runs: behind its result, and the new branch hears it anew.
    llm.during = lambda: notes.write("wish", "WHILE", USER)
    _say(llm, call(action="list"), "seen", "new")
    await creature.run("turn C", timeout=30)
    assert "WHILE" in str(llm.last_messages[-1]["content"])
    assert llm.last_messages[-1]["role"] == "user"
    assert str(_rebuilt(agent).to_messages(slips=True)).count("WHILE") == 1
    assert "WHILE" not in str(agent.controller.conversation.snapshot_messages()[-1])
    await agent.regenerate_last_response()
    # A text format keeps the tool results of the answer it replaces.
    if call is _native:
        assert str(llm.last_messages[-1]["content"]).endswith("turn C")
    assert _request(llm).count("WHILE") == 1

    # After a clear the notes come back whole, a deleted one does not.
    notes.write("late", "AFTER-CLEAR", USER)
    notes.delete("wish", USER)
    clear = ClearCommand()
    await clear.execute("--force", UserCommandContext(agent=agent))
    _say(llm, "fresh")
    await creature.run("turn D", timeout=30)
    request = _request(llm)
    assert request.count(PLAIN) == 1 and request.count("AFTER-CLEAR") == 1
    assert "WHILE" not in request and "NOTE-ONE" in request


async def _exercise_kept(
    agent: Any, creature: Any, llm: ScriptedLLM, call: Any, config: Path, folder: Path
) -> None:
    """What one session keeps, another in the same folder has; elsewhere nobody has it."""
    _say(llm, call(action="write", name="build", content="USE-UV", where="kept"), "ok")
    await creature.run("turn E", timeout=30)
    assert _request(llm).count("Saved kept note") == 1
    told = [r for r in await agent.conversation_records() if r.kind == "memory"]
    assert (told[-1].name, told[-1].source) == ("build", "kept")
    assert told[-1].turn == (await agent.conversation_records())[-1].turn
    assert {r.source for r in told[:-1]} == {"session"}
    # The answer is replaced, its note stays: the next one hears of it.
    if call is _native:
        _say(llm, "instead")
        await agent.regenerate_last_response()
        said = str(llm.last_messages[-1]["content"])
        assert "An answer that was replaced changed your memory" in said
    assert "build" not in _texts(agent)

    other = NativeNotesLLM(
        [
            "hello",
            call(action="edit", name="build", old="UV", content="UV-RUN"),
            "done",
        ]
    )
    async with Terrarium(session_dir=folder / "others") as engine:
        guest = await engine.add_creature(str(config), llm=other, pwd=folder)
        await guest.run("hi", timeout=30)
        assert "## build (kept, last changed " in _request(other)
        assert "NOTE-ONE" not in _request(other) and "USE-UV" in _request(other)
        await guest.run("improve", timeout=30)
        assert guest.agent.kept_notes.get("build").text == "USE-UV-RUN"

        away = folder / "elsewhere"
        away.mkdir()
        stranger = ScriptedLLM(["hello"])
        third = await engine.add_creature(str(config), llm=stranger, pwd=away)
        await third.run("hi", timeout=30)
        assert "USE-UV" not in _request(stranger)

    _say(llm, "I see")
    await creature.run("turn F", timeout=30)
    said = str(llm.last_messages[-1]["content"])
    assert "Another session changed your memory. The kept note 'build' now" in said


async def _exercise_long_use(root: Path, config: Path) -> None:
    """Notes that contradict each other, a hand in the files, a renamed folder."""
    folder = root / "otter"
    folder.mkdir()
    log = "\n".join(f"run {i} took {i * 7} s" for i in range(9000))
    keep = {"action": "write", "where": "kept"}
    async with Terrarium(session_dir=root / "weeks") as engine:

        async def session(*answers: str) -> tuple[Any, NativeNotesLLM]:
            llm = NativeNotesLLM([*answers, "ok"])
            creature = await engine.add_creature(str(config), llm=llm, pwd=folder)
            return creature, llm

        spring, _ = await session(
            _native(**keep, name="project", content="Called Otter.\nIn src/otter."),
            _native(**keep, name="deploy", content="Deploy: git push heroku main."),
            _native(**keep, name="log", content=log),
        )
        await spring.run("go", timeout=30)
        notes = spring.agent.kept_notes.place.path
        (notes / "wishes.md").write_bytes("Short answers.\r\n".encode("utf-16"))
        (notes / "photo.md").write_bytes(b"\xff\xfe\x00")

        # The short ones stand whole, and a change names what it makes doubtful.
        summer, llm = await session(
            _native(**keep, name="deployment", content="We left heroku for Fly."),
            _native(
                action="edit",
                name="project",
                old="Called Otter",
                content="Called Heron",
            ),
            _native(action="delete", name="log"),
            _native(action="read", name="log", find="run 8765 "),
        )
        await summer.run("go on", timeout=30)
        start = str(llm.last_messages[1]["content"])
        assert "by someone who opened its file)\nShort answers.\n" in start
        assert "git push heroku main" in start and "Read the note for the rest" in start
        told = [str(m["content"]) for m in llm.last_messages if m["role"] == "tool"]
        assert "- deploy (kept, " in told[0]
        assert "'Otter' still stands" in told[1] and "In src/otter." in told[1]
        assert "you had not read kept note 'log'" in told[2]
        assert len(told) == 4 and told[3].endswith(f"run 8765 took {8765 * 7} s")
        before = {n.name: n.text for n in summer.agent.kept_notes.current().values()}
        assert before["log"] == log
        # A plugin learns the same: which notes there are, and which stand whole.
        context = PluginContext(_host_agent=(await session())[0].agent)
        there = {note.name: note for note in await context.memory()}
        assert {name: note.text for name, note in there.items()} == before
        assert {name for name in there if not there[name].whole} == {"log"}
        assert there["deploy"].where == "kept"

        # The folder gets the new name of the project: its notes are offered.
        folder = root / "heron"
        folder.mkdir()
        (root / "otter").rmdir()
        autumn, llm = await session()
        service = LocalTerrariumService(engine)
        args = {"creature_id": autumn.creature_id}
        found = await service.node_call(
            "memory.read", args, creature=autumn.creature_id
        )
        (one,) = found["kept"]["former"]
        assert found["notes"] == [] and one["name"] == "otter"
        asked = UserCommandContext(agent=autumn.agent)
        said = (await MemoryCommand().execute("", asked)).output
        assert "otter had " in said and "/memory from otter" in said
        args["folder"] = one["folder"]
        taken = await service.node_call(
            "memory.take_over", args, creature=autumn.creature_id
        )
        assert {n["name"]: n["text"] for n in taken["notes"]} == before
        assert taken["kept"]["unread"] == ["photo.md"]
        assert taken["kept"]["former"] == [] and taken["kept"]["name"] == "heron"
        said = (await MemoryCommand().execute("", asked)).output
        assert "Short answers." in said and "photo.md" in said
        assert len(said) < 3000 and "/memory log]" in said
        listed = [
            line[3:].split(" (")[0] for line in said.split("\n") if line[:3] == "## "
        ]
        newest_first = [note["name"] for note in taken["notes"]]
        assert listed == newest_first[::-1], "the newest stands beside the prompt"
        await autumn.run("and now?", timeout=30)
        assert "We left heroku for Fly." in _request(llm)
        await _exercise_corrections(autumn, llm, service)


async def _exercise_corrections(creature: Any, llm: ScriptedLLM, service: Any) -> None:
    """One note is corrected and the others are named; what was lost is taken back."""
    agent, cid = creature.agent, creature.creature_id
    asked = UserCommandContext(agent=agent)

    async def say(words: str) -> str:
        done = await MemoryCommand().execute(words, asked)
        return str(done.output or done.error)

    # The creature: a note of the session makes a kept one doubtful, and an old
    # note that it reads says how old it is.
    llm.script = [ScriptEntry("ok")] * llm.call_count
    llm.script += [
        ScriptEntry(answer)
        for answer in (
            _native(action="write", name="plan", content="1. data in tools/club.db\n"),
            "ok",
            _native(action="write", name="data", where="kept", content="tools/club.db"),
            _native(
                action="edit", name="plan", old="tools/club.db", content="db/club.db"
            ),
            _native(action="read", name="deploy"),
            _native(action="read", name="plan"),
            _native(action="delete", name="deploy"),
            "ok",
            _native(action="read", name="plan"),
            "ok",
        )
    ]
    for turn in ("plan", "move the data", "read it"):
        await creature.run(turn, timeout=30)
    told = [str(m["content"]) for m in llm.last_messages if m["role"] == "tool"][-6:]
    assert "'tools/club.db' still stands in these" in told[1]
    assert "- data (kept, " in told[1]
    assert told[3].startswith("1. data in db/club.db"), "this turn wrote it"
    assert "This note" not in told[3] and "last changed 1 turn ago" in told[5]

    # The user: the same for a correction, and what a note said before.
    said = await say("set data There are 40 boats")
    assert "still stands" not in said
    await say('set "wishes" Short answers, 40 boats')
    said = await say("set data There are 42 boats")
    assert "'40 boats' still stands in 'wishes'" in said
    listed = await say("before data")
    assert listed.index("tools/club.db") < listed.index("40 boats"), "newest last"
    await say("back data 2")
    assert agent.kept_notes.get("data").text == "tools/club.db"

    # The creature deleted a kept note; it is named and comes back to its place.
    assert "Deleted: deploy" in await say("")
    args = {"creature_id": cid, "name": "deploy", "where": "kept"}
    (lost,) = (await service.node_call("memory.earlier", args, creature=cid))["texts"]
    assert "git push heroku main" in lost["text"]
    await say("back deploy")
    assert agent.kept_notes.get("deploy").text == lost["text"]
    assert "Deleted:" not in await say("")

    # A kept note goes back into this session alone, and the creature hears it once.
    llm.script = [ScriptEntry("ok")] * (llm.call_count + 9)
    await creature.run("read the news", timeout=30)
    assert "only in this session" in await say("here data")
    assert agent.kept_notes.get("data") is None
    assert _texts(agent)["data"] == "tools/club.db"
    await creature.run("and?", timeout=30)
    said = str(llm.last_messages[-1]["content"])
    assert "Of 'data' there is now only your own note of this session" in said
    assert "now says" not in said and "is deleted" not in said
    await creature.run("and now?", timeout=30)
    assert llm.last_messages[-1]["content"] == "and now?"


async def _exercise_plan(root: Path) -> None:
    """The creature forgets to tick its plan, also over a restart of KT."""
    root.mkdir()
    config = root / "config.yaml"
    config.write_text(
        "name: planner\ntool_format: native\nsystem_prompt: You work.\n"
        "tools: [write]\ninput: {type: none}\noutput: {type: none}\n",
        encoding="utf-8",
    )
    plan = "- [ ] parser in src/parser.py\n- [ ] report in src/report.py"
    files = ("src/parser.py", "src/report.py")
    llm = NativeNotesLLM(
        [
            _native(action="write", name="plan", content=plan),
            "planned",
            *(
                answer
                for path in files
                for answer in (_native(tool="write", path=path, content="x = 1"), "ok")
            ),
        ]
    )
    async with Terrarium(session_dir=root / "sessions") as engine:
        planner = await engine.add_creature(str(config), llm=llm, pwd=root)
        for turn in ("plan", "parse", "report"):
            assert (await planner.run(turn, timeout=30)).ok
        assert [(root / path).exists() for path in files] == [True, True]
        path = Path(planner.agent.session_store.path)

    llm = NativeNotesLLM(["ok"] * 9)
    async with await Terrarium.resume(str(path), llm=llm) as engine:
        (planner,) = engine.list_creatures()
        await planner.run("go on", timeout=30)
        assert "still open" not in _request(llm)
        await planner.run("and on", timeout=30)
        said = str(llm.last_messages[-1]["content"])
        assert "- 'plan': [ ] parser in src/parser.py\n" in said
        assert "report" not in said
        await planner.run("further", timeout=30)
        assert _request(llm).count("still open") == 1


def _raw_types(store: SessionStore) -> set[str]:
    """The event types of the notes as the file holds them."""
    rows = [store.events.raw[key] for key in store.events.keys()]
    return {row["type"] for row in rows if row["type"].startswith(("note_", "memory_"))}


async def _exercise_former_names(source: Path, folder: Path, config: Path) -> None:
    """A session that recorded its notes under the former event names."""
    former = {"memory_changed": "note_changed", "memory_seen": "note_seen"}
    folder.mkdir()
    old = folder / "old.kohakutr"
    shutil.copy(source, old)
    store = SessionStore(old)
    for key in list(store.events.keys()):
        row = store.events.raw[key]
        if row["type"] in former:
            store.events.raw[key] = {**row, "type": former[row["type"]]}
    store.close()

    # The history, and a fork; neither changes the file.
    store = SessionStore(old)
    assert _raw_types(store) == set(former.values())
    said = [r for r in read_conversation(store, "keeper") if r.kind == "memory"]
    assert {"plan", "wish", "late"} <= {record.name for record in said}
    last = store.get_events("keeper")[-1]["event_id"]
    child = store.fork(str(folder / "fork.kohakutr"), at_event_id=last)
    assert _raw_types(child) == set(former)
    assert _raw_types(store) == set(former.values())
    child.close()
    store.close()

    for name in ("old", "fork"):
        llm = ScriptedLLM(["back"] * 5)
        path = folder / f"{name}.kohakutr"
        async with await Terrarium.resume(str(path), llm=llm) as engine:
            keeper = engine.list_creatures()[0]
            notes = notes_of(keeper.agent)
            assert _texts(keeper.agent)["late"] == "AFTER-CLEAR"
            assert _texts(keeper.agent)["plan"].startswith("NOTE-ONE")
            assert "wish" not in notes and notes.has_seen(notes.get("late"))
            assert (await keeper.run("and now?", timeout=30)).ok
            assert "now says" not in str(llm.last_messages[-1]["content"])
            notes.write("late", f"NEW-{name}", USER)

            # Merged with another session, whose file gets or gives the events.
            other = await engine.add_creature(
                str(config), llm=ScriptedLLM(["ok"] * 5), name="other", pwd=folder
            )
            await engine.connect(keeper, other, channel="team")
            assert keeper.graph_id == other.graph_id
            merged = keeper.agent.session_store
            texts, path = _texts(keeper.agent), Path(merged.path)
            live = {*keeper.agent._parent_branch_path}
            live.add((keeper.agent._turn_index, keeper.agent._branch_id))
            assert {e["type"] for e in merged.get_events("keeper")} >= set(former)
        merged = SessionStore(path)
        pad = Scratchpad()
        restore_scratchpad(merged, "keeper", pad)
        merged.close()
        assert {n: c.text for n, c in pad.notes.at(live).items()} == texts
        assert texts["late"] == f"NEW-{name}"


async def exercise_memory(root: Path, tool_format: str) -> None:
    """Drive one creature that lists no tools through the life of its notes."""
    call = _native if tool_format == "native" else _bracket
    folder = root / tool_format
    folder.mkdir(parents=True)
    config = folder / "config.yaml"
    config.write_text(
        f"name: keeper\ntool_format: {tool_format}\nsystem_prompt: You work.\n"
        "tools: []\ninput: {type: none}\noutput: {type: none}\n"
        "compact: {keep_recent_turns: 1, cooldown_seconds: 0}\n",
        encoding="utf-8",
    )
    llm = NativeNotesLLM(
        [
            call(action="write", name="plan", content=f"NOTE-ONE\nkey {KEY}"),
            "saved",
            "two",
            "three",
            "four",
            call(action="write", name="plan", content="NOTE-TWO"),
            "saved",
        ]
        + ["ok"] * 20
    )
    summaries = ScriptedLLM([SUMMARY] * 10)
    async with Terrarium(session_dir=folder / "sessions") as engine:
        creature = await engine.add_creature(str(config), llm=llm, pwd=folder)
        service = LocalTerrariumService(engine)
        agent = creature.agent
        assert "memory" in agent.registry.list_tools()
        for turn in range(1, 6):
            assert (await creature.run(f"turn {turn}", timeout=30)).ok
        assert _texts(agent) == {"plan": "NOTE-TWO"}
        noted = [
            event["text"]
            for event in agent.session_store.get_events("keeper")
            if event["type"] == "memory_changed"
        ]
        assert noted == ["NOTE-ONE\nkey sk-a...[masked]", "NOTE-TWO"]

        # What the user changes while nothing runs is saved at once.
        assert (
            await service.patch_scratchpad(creature.creature_id, {"wish": "SHORT"})
        )["wish"] == "SHORT"

        # The notes of the summarized turns stand behind the summary; the newer
        # write stays where the creature made it. A text format records no source
        # turns: its summary has the notes as they are and stays on its branch.
        summary = await _compact(agent, summaries)
        written, notes = summary.split(AFTER_SUMMARY)
        assert SUMMARY in written and "turn 1" in written and notes.endswith(END)
        native = tool_format == "native"
        assert ("NOTE-ONE" in summary) == native == ("NOTE-TWO" not in summary)
        assert KEY not in summary and "SHORT" in summary
        age = "3 turns before the last one" if native else "in the last turn"
        assert f"## plan (written {age} summarized)\nNOTE-" in summary

        # Turn 5 again: the note of the replaced turn is gone, the rest holds.
        await service.edit_message(
            creature.creature_id, -1, "turn 5 differently", turn_index=5
        )
        assert _texts(agent)["plan"].startswith("NOTE-ONE")
        request = _request(llm)
        assert "NOTE-TWO" not in request and "NOTE-ONE" in request
        assert (SUMMARY in request) == native and "SHORT" in request
        await agent.select_branch(5, 1)
        assert _texts(agent)["plan"] == "NOTE-TWO"
        await agent.select_branch(5, 2)
        assert _texts(agent)["plan"].startswith("NOTE-ONE")

        # The next summary is written without the notes and gets them anew.
        for turn in range(6, 9):
            await creature.run(f"turn {turn}", timeout=30)
        before = len(summaries.call_log)
        summary = await _compact(agent, summaries)
        asked = str(summaries.call_log[before:])
        assert AFTER_SUMMARY not in asked and (SUMMARY in asked) == native
        assert summary.count(AFTER_SUMMARY) == 1 and summary.count("NOTE-ONE") == 1

        await _exercise_slips(agent, creature, llm, call)
        await _exercise_kept(agent, creature, llm, call, config, folder)
        kept = _texts(agent)
        path = Path(agent.session_store.path)
    await _exercise_former_names(path, folder / "former", config)
    if tool_format == "native":
        await _exercise_long_use(folder, config)
        await _exercise_plan(folder / "plan")

    async with await Terrarium.resume(str(path), llm=ScriptedLLM(["back"])) as engine:
        restored = engine.list_creatures()[0]
        assert _texts(restored.agent) == kept
        assert (await restored.run("and now?", timeout=30)).ok
        request = _request(restored.agent.llm)
        assert AFTER_SUMMARY not in request and request.count(PLAIN) == 1
        assert request.count("AFTER-CLEAR") == 1 and "WHILE" not in request
        assert request.count("USE-UV-RUN") == 1, "told before the resume, not again"
        first = await _compact(restored.agent, ScriptedLLM([SUMMARY] * 5))
        assert "USE-UV-RUN" in first
        # The notes behind a restored summary are recognized as such.
        await restored.run("and then?", timeout=30)
        again = ScriptedLLM([SUMMARY] * 5)
        summary = await _compact(restored.agent, again)
        assert AFTER_SUMMARY not in str(again.call_log)
        assert summary.count(AFTER_SUMMARY) == 1
