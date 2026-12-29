"""A creature asks its user with ``ask``: waiting or not, with a yes that lets calls run."""

import asyncio
import json
import time
from pathlib import Path

import pytest

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.config.types import InputConfig, OutputConfig, ToolConfigItem
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.run_sync.leave_out import copy_for_others, own_copy
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.questions import open_questions_in
from kohakuterrarium.studio.persistence.files.bring_in import import_session_file
from kohakuterrarium.studio.sessions.creature.asking import asking_of, choose_asking
from kohakuterrarium.studio.sessions.live.run_classes import (
    apply_run_classes,
    read_killed_jobs,
    read_run_classes,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.direct import (
    answer_question,
    open_questions_of,
    question_of,
)
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM

from tests.helpers.packages.git_tree import Tree
from tests.helpers.waiting import wait_until


async def _asking(talk: "_Talk") -> dict:
    service = LocalTerrariumService(talk.engine)
    return await asking_of(service, talk.ada.creature_id)


async def _choose(talk: "_Talk", choice: str) -> dict:
    service = LocalTerrariumService(talk.engine)
    return await choose_asking(service, talk.ada.creature_id, choice)


def _ask(**args: object) -> str:
    lines = [
        f"@@{key}={value if isinstance(value, str) else json.dumps(value)}"
        for key, value in args.items()
    ]
    return "\n".join(["[/ask]", *lines, "[ask/]"])


def _bash(command: str) -> str:
    return f"[/bash]\n@@command={command}\n[bash/]"


def _write(path: Path, text: str) -> str:
    return f"[/write]\n@@path={path.as_posix()}\n{text}\n[write/]"


@pytest.fixture(autouse=True)
def _boot(monkeypatch):
    """Restarts change the boot of this process."""
    monkeypatch.setattr(run_state, "BOOT_ID", run_state.BOOT_ID)


class _Talk:
    """One creature of a server, and the user who looks at its questions."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.sessions = folder / "sessions"
        self.engine = Terrarium(served=True, session_dir=self.sessions)

    async def begin(self, *script: str, plugins: list[dict] | None = None) -> None:
        self.llm = ScriptedLLM(list(script))
        config = AgentConfig(
            name="ada",
            model="scripted",
            system_prompt="x",
            agent_path=self.folder,
            tools=[
                ToolConfigItem(name=name, type="builtin")
                # Two names of older configurations: one is ``ask`` now, one is gone.
                for name in ("ask_user", "show_card", "write", "bash")
            ],
            plugins=plugins or [],
            input=InputConfig(type="none"),
            output=OutputConfig(type="none"),
            tool_format="bracket",
        )
        self.ada = await self.engine.add_creature(
            config, pwd=str(self.folder), llm=self.llm
        )
        self.path = self.store.path
        run_state.set_lifecycle(self.store, live=True)

    @property
    def store(self) -> SessionStore:
        return self.engine._session_stores[self.ada.graph_id]

    async def restart(self, *script: str, path: str = "") -> dict:
        """The server stops and comes back with the saved session, or that of ``path``."""
        run_state.mark_shutdown(self.store)
        await self.engine.shutdown()
        run_state.BOOT_ID = run_state.new_node_boot()
        self.path = path or self.path
        classes, jobs = read_run_classes(self.path), read_killed_jobs(self.path)
        self.engine = Terrarium(served=True, session_dir=self.sessions)
        self.llm = ScriptedLLM(list(script))
        await self.engine.adopt_session(self.path, llm=self.llm)
        self.ada = self.engine.list_creatures()[0]
        run_state.thaw(self.store)
        run_state.set_lifecycle(self.store, live=True)
        return await apply_run_classes(
            self.engine, self.ada.graph_id, classes, nudge=True, jobs=jobs
        )

    def say(self, text: str) -> asyncio.Task:
        return asyncio.create_task(self.ada.agent.inject_input(text, source="web"))

    def heard(self) -> str:
        return str(self.ada.agent.controller.conversation.to_messages())

    def questions(self) -> list:
        return open_questions_of(self.ada)

    def open_events(self) -> list:
        return self.ada.agent.output_router.widgets.questions.open_events()

    def press(self, question_id: str, action: str, **values: object) -> str:
        question = next(q for q in self.questions() if q.is_called(question_id))
        reply = UIReply(question.id, action, values, timestamp=time.time())
        submit = self.ada.agent.output_router.submit_reply_with_status
        status = submit(reply)[1]
        assert submit(reply)[1] == status, "a client that lost the answer asks again"
        return status

    async def asked(self, title: str):
        def found():
            return next((q for q in self.questions() if title in q.text), None)

        return await wait_until(found, what=f"the question {title!r}")

    async def hears(self, text: str) -> None:
        await wait_until(lambda: text in self.heard(), what=f"{text!r} in the chat")

    async def rests(self) -> None:
        await wait_until(
            lambda: self.ada.turn_status()["state"] not in ("running", "waiting"),
            what="rest",
        )


async def test_a_question_is_answered_before_and_after_the_creature_went_on(tmp_path):
    talk = _Talk(tmp_path)
    await talk.begin(
        _ask(title="Which jar?", options=["Glass", "Clay"], wait=True),
        _ask(title="How big?", wait=True),
        "Both answers are in.",
    )
    turn = talk.say("go")

    # A choice may be typed by its number; anything else is an answer too.
    await talk.asked("Which jar?")
    assert talk.ada.turn_status()["state"] == "waiting"
    answer_question(question_of(talk.ada), "2", user="user")
    await talk.asked("How big?")
    # Words typed in the chat answer the question that waits.
    await talk.say("as big as a hand")
    await turn
    assert 'picked "Clay"' in talk.heard() and "as big as a hand" in talk.heard()
    assert talk.questions() == []

    # Without waiting the turn ends, and the answer is a message of its own.
    talk.llm.script += ScriptedLLM(
        [
            _ask(title="Fern or moss?", options=["Fern", "Moss"]),
            "I go on.",
            "Moss it is.",
        ]
    ).script
    await talk.say("next")
    question = await talk.asked("Fern or moss?")
    assert question_of(talk.ada) is None
    assert talk.ada.turn_status()["questions"][0]["text"] == "Fern or moss?"
    assert talk.press(question.id, "submit", selected="2") == "accepted"
    await talk.hears("Moss it is.")
    assert 'Fern or moss?"] picked "Moss"' in talk.heard()

    # Work without a word on what a yes does is shown at once, with a plain yes; and
    # options beside a yes are shown as options, and the creature is told.
    await talk.rests()
    (tmp_path / "shelf.txt").write_text("oak\n", encoding="utf-8")
    talk.llm.script += ScriptedLLM(
        [
            _ask(title="Is the shelf right?", show=["shelf.txt"]),
            _ask(title="Oak or ash?", options=["Oak", "Ash"], yes="I buy it."),
            "Both are shown.",
            "The shelf is right.",
            "Ash it is.",
        ]
    ).script
    await talk.say("a shelf")
    shelf = await talk.asked("Is the shelf right?")
    wood = await talk.asked("Oak or ash?")
    assert "a plain Yes and No" in talk.heard() and "no Yes on it" in talk.heard()
    assert talk.press(shelf.id, "yes") == "accepted"
    await talk.hears("The shelf is right.")
    assert talk.press(wood.id, "submit", selected="2") == "accepted"
    await talk.hears("Ash it is.")
    assert 'Oak or ash?"] picked "Ash"' in talk.heard()

    # What it says it ran stands beside how that ended, the newest run of each.
    await talk.rests()
    ran = [
        "git --version   # fine",
        "exit 3",
        "pytest -q",
        "false",
        "true && echo 'a; b'",
        "echo once",
    ]
    talk.llm.script += ScriptedLLM(
        [
            _bash("echo once"),
            # The exit code of a chain says nothing of what stood before a ";", and
            # one that failed not what failed in it, though it worked before.
            _bash("false; git --version && true && echo 'a; b'"),
            _bash("echo once && exit 4"),
            _bash("exit 3"),
            _ask(title="Good enough?", ran=ran),
            "Handed in.",
        ]
    ).script
    await talk.say("prove it")
    spec = next(e for e in talk.open_events() if e.payload["title"] == "Good enough?")
    assert spec.payload["ran_worked"] == [True, False, None, None, True, None]
    await talk.engine.shutdown()


async def test_a_question_outlives_the_server_and_takes_a_late_answer(
    tmp_path,
):
    talk = _Talk(tmp_path)
    await talk.begin(_ask(title="Paint it?", wait=True), "unused")
    turn = talk.say("go")
    question = await talk.asked("Paint it?")

    def used():
        return talk.store.load_meta()["last_active"]

    before = used()
    back = await talk.restart("unused")
    turn.cancel()

    # It stood still for the answer, so nothing goes on, and nothing is asked twice.
    assert back["interrupted"] == [] and back["killed"] == {}
    assert read_run_classes(talk.path) == {"ada": "idle"}

    # However often the server starts, the creature stands still for it, and no
    # start is a use of the session.
    await talk.restart("Something else is done.", "I paint it green.")
    assert [one.id for one in talk.questions()] == [question.id]
    assert question_of(talk.ada) is None
    assert talk.ada.turn_status()["questions"][0]["wait"] is True
    assert [one.payload["wait"] for one in talk.open_events()] == [True]
    assert used() == before

    # Another message than the answer lets it go on, and the question stays open.
    await talk.say("do something else first")
    await talk.hears("Something else is done.")
    await talk.rests()
    assert talk.ada.turn_status()["questions"][0]["wait"] is False
    assert [one.id for one in talk.questions()] == [question.id]
    assert used() > before
    answer_question(talk.questions()[0], "yes, green", user="user")
    await talk.hears("I paint it green.")
    assert 'Paint it?"' in talk.heard() and "yes, green" in talk.heard()
    await talk.rests()

    talk.llm.script += ScriptedLLM([_ask(title="Then sell it?"), "Later."]).script
    await talk.say("and then?")
    await talk.asked("Then sell it?")
    await talk.rests()
    await talk.engine.shutdown()
    listed = open_questions_in(read_session_meta(talk.path))
    assert [(one["creature"], one["text"]) for one in listed] == [
        ("ada", "Then sell it?")
    ]

    # A fork can answer it too, but lists of sessions show it once.
    source = SessionStore(talk.path)
    last = max(event["event_id"] for event in source.get_events("ada"))
    path = str(tmp_path / "sessions" / f"fork{Path(talk.path).suffix}")
    source.fork(path, at_event_id=last).close()
    source.close()
    assert open_questions_in(read_session_meta(path)) == []
    talk.engine = Terrarium(served=True, session_dir=talk.sessions)
    await talk.engine.adopt_session(talk.path, llm=ScriptedLLM(["unused"]))
    talk.ada = talk.engine.list_creatures()[0]
    await talk.restart(_ask(title="Who wants it?"), "Asked.", path=path)
    desk = talk.ada.agent.output_router.widgets.questions
    assert [e.payload.get("inherited") for e in desk.open_events()] == [True]
    assert talk.questions() == []
    await talk.say("and now?")
    await talk.asked("Who wants it?")
    assert [one["text"] for one in talk.ada.turn_status()["questions"]] == [
        "Who wants it?"
    ]
    await talk.engine.shutdown()


async def test_a_bare_no_wakes_a_creature_that_stood_still_when_its_server_went(
    tmp_path,
):
    talk = _Talk(tmp_path)
    await talk.begin(_ask(title="Paint it?", wait=True), "unused")
    turn = talk.say("go")
    question = await talk.asked("Paint it?")
    await talk.restart("Then it stays grey.")
    turn.cancel()
    assert talk.press(question.id, "no") == "accepted"
    await talk.hears("Then it stays grey.")
    assert talk.questions() == []
    await talk.engine.shutdown()


async def test_only_a_pressed_yes_lets_the_listed_calls_run_once(tmp_path):
    talk = _Talk(tmp_path)
    here, elsewhere = tmp_path / "a.txt", tmp_path / "b.txt"
    listed = {"path": here.as_posix(), "content": "one"}
    entry = f"write {json.dumps(listed)}"
    # The same call, written the way a model writes its own calls.
    as_object = {"tool": "write", "args": listed}
    call = f"[/write]\n@@path={here.as_posix()}\none\n[write/]"
    await talk.begin(
        _ask(title="Put it in?", then=[entry]),
        "Handed in.",
        # Another version takes the place of the first.
        "second",
        plugins=[{"name": "permgate", "options": {"gated_tools": ["write"]}}],
    )
    await talk.say("go")
    first = await talk.asked("Put it in?")
    await talk.rests()
    talk.llm.script[2:] = ScriptedLLM(
        [
            _ask(id=first.id.split("-")[0], title="Put it in now?", then=[as_object]),
            "New version.",
            call,
            call,
            _write(elsewhere, "two"),
            "done",
        ]
    ).script
    # Remarks bring another version of the question they answer.
    remark = {"place": "a.txt:1", "text": "say two"}
    assert talk.press(first.id, "submit", remarks=[remark]) == "accepted"
    second = await talk.asked("Put it in now?")
    assert "- a.txt:1: say two" in talk.heard()
    assert [one.id for one in talk.questions()] == [second.id]
    assert second.id == f"{first.id.split('-')[0]}-2"
    await talk.rests()

    # The creature is told to do what the yes comes with before the calls.
    left_out = {"place": "b.txt", "text": "leave this out"}
    assert talk.press(second.id, "yes", remarks=[left_out]) == "accepted"
    await talk.hears("Do that first; then make each call you listed")
    assert "- b.txt: leave this out" in talk.heard()
    # The same call again, and another one, are asked about as always.
    for path in (here, elsewhere):
        await wait_until(lambda: question_of(talk.ada), what="an approval")
        approval = question_of(talk.ada)
        assert approval.is_approval and path.name in approval.detail + approval.text
        if path is here:
            assert here.read_text() == "one"
        here.unlink(missing_ok=True)
        talk.press(approval.id, "deny")
        await wait_until(
            lambda: (now := question_of(talk.ada)) is None or now.id != approval.id
        )
    await talk.hears("done")
    assert not here.exists() and not elsewhere.exists()
    await talk.engine.shutdown()


async def test_a_yes_holds_after_a_restart_and_not_for_who_gets_the_session(tmp_path):
    talk = _Talk(tmp_path)
    first, second, other = (tmp_path / name for name in ("a.txt", "b.txt", "c.txt"))
    calls = [
        {"tool": "write", "args": {"path": file.as_posix(), "content": "one"}}
        for file in (first, second)
    ]
    await talk.begin(
        _ask(title="Put them in?", then=calls),
        "Handed in.",
        "Later.",
        plugins=[{"name": "permgate", "options": {"gated_tools": ["write"]}}],
    )
    await talk.say("go")
    question = await talk.asked("Put them in?")
    await talk.rests()
    assert talk.press(question.id, "yes") == "accepted"
    await talk.hears("Later.")
    await talk.rests()

    # KT was started again: the listed call runs, once, and only that one.
    await talk.restart(_write(first, "one"), _write(first, "two"), "Both written.")
    turn = talk.say("now")
    await wait_until(lambda: question_of(talk.ada), what="an approval")
    assert first.read_text() == "one"
    talk.press(question_of(talk.ada).id, "allow_session")
    await turn
    assert first.read_text() == "two"

    await talk.restart(_write(other, "one"), "Written.")
    await asyncio.wait_for(talk.say("and the other"), 30)
    assert other.read_text() == "one"

    # It is let go ahead with everything, which is about the own session only.
    told = await _choose(talk, "free")
    assert (told["asks"], told["whose"]) == (False, "here")

    # One more listed call was not made yet; who gets the session is asked about it.
    given = talk.sessions / "given.kohakutr"
    copy_for_others(Path(talk.path)).rename(given)
    whole = tmp_path / "elsewhere" / "whole.kohakutr"
    whole.parent.mkdir()
    own_copy(Path(talk.path)).rename(whole)
    imported = talk.sessions / f"{import_session_file(whole, talk.sessions)}.kohakutr"
    own = str(talk.path)
    for path in (given, imported):
        await talk.restart(_write(second, "one"), "Refused.", path=str(path))
        turn = talk.say("the second one")
        assert (await _asking(talk))["whose"] != "here"
        await wait_until(lambda: question_of(talk.ada), what="an approval")
        assert not second.exists()
        talk.press(question_of(talk.ada).id, "deny")
        await turn
    # The own session makes it without asking.
    await talk.restart(_write(second, "one"), "Written.", path=own)
    assert await _asking(talk) == told
    await asyncio.wait_for(talk.say("the second one"), 30)
    assert second.read_text() == "one"
    await talk.engine.shutdown()


async def test_a_message_beside_an_approval_leaves_the_call_waiting(tmp_path):
    talk = _Talk(tmp_path)
    file = tmp_path / "a.txt"
    await talk.begin(
        _write(file, "one"),
        "It waits for you.",
        "Written.",
        plugins=[{"name": "permgate", "options": {"gated_tools": ["write"]}}],
    )
    talk.ada.agent.output_router.note_answer()
    turn = talk.say("write it")
    await wait_until(lambda: question_of(talk.ada), what="an approval")
    (job,) = talk.ada.agent.executor.job_store.get_running_jobs()
    await wait_until(lambda: job.waiting_for == "user")
    await talk.say("what is going on?")
    # The creature reads what the call waits for.
    await talk.hears("waits for the user")
    await talk.hears("It waits for you.")
    assert not file.exists()

    talk.press(question_of(talk.ada).id, "allow_once")
    await talk.hears("Written.")
    await turn
    assert file.read_text() == "one" and job.waiting_for == ""
    await talk.engine.shutdown()


async def test_work_on_a_branch_goes_in_after_one_yes(tmp_path):
    talk = _Talk(tmp_path)
    tree = Tree(tmp_path)
    tree.write(".gitignore", "sessions/\n")
    tree.commit(**{"lamp.txt": "dim\n"})
    tree.git("switch", "-q", "-c", "lamp")
    tree.write("lamp.txt", "bright\n")
    tree.write("shade.txt", "nobody added me\n")
    into = [
        "git add lamp.txt shade.txt && git commit -q -m lamp",
        "git switch -q main && git merge -q lamp",
    ]
    in_json = json.dumps({"command": into[1]})
    look = {"title": "Take the lamp?", "show": ["git diff main"]}
    vain = "You can try the lamp. No merge will run."
    await talk.begin(
        # A yes that does nothing comes back with one word, once.
        _ask(title="Take the lamp?", yes=vain),
        _ask(title=f"Try the lamp? {'It is bright and new. ' * 12}", yes=vain),
        "Handed in.",
        _ask(**look, then=[], yes=vain),
        # A yes that brings nothing in, and a choice of one, come back to the creature.
        _ask(**look, yes="It is in main."),
        _ask(title="Take the lamp?", options=["Yes"]),
        # A yes and a no written as options, which have no Yes.
        _ask(**look, options=["Merge", "Leave it"], then=into),
        # A call that would be shown as something else than what it says.
        _ask(**look, then=[{"tool": "bash", "args": into[1]}]),
        _ask(**look, then=[{"tool": "bsh", "args": {"command": into[1]}}]),
        _ask(**look, then=[{"tool": "bash", "args": {"command": "ls"}, "cwd": "/"}]),
        # The id is a name of its own, and the tool stands before the command, once
        # as Claude Code calls it.
        _ask(
            **look,
            id="lamp",
            then=[
                f"mcp__kt__bash {json.dumps({'command': into[0]})}",
                {"name": "bash", "arguments": in_json},
            ],
        ),
        "Handed in.",
        # A step into the folder it runs in anyway changes nothing.
        _bash(f'cd "{tmp_path.as_posix()}" && {into[0]}'),
        _bash(into[1]),
        "It is in.",
        plugins=[{"name": "permgate", "options": {"gated_tools": ["bash"]}}],
    )
    await talk.say("a lamp")
    tried = await talk.asked("Try the lamp?")
    await talk.rests()
    assert [one.id for one in talk.questions()] == [tried.id]
    assert talk.heard().count("Not shown yet") == 1
    talk.press(tried.id, "no")
    await talk.say("a better lamp")
    question = await talk.asked("Take the lamp?")
    await talk.rests()
    assert talk.heard().count("Not shown yet") == 2
    assert "`then` is missing" in talk.heard() and "no choice" in talk.heard()
    assert talk.heard().count("cannot be read") == 3
    [card] = talk.open_events()
    assert [one["shown"] for one in card.payload["then"]] == into
    [shown] = card.payload["show"]
    assert shown["name"] == "lamp.diff"
    [copy] = (tmp_path / "sessions").rglob("lamp.diff")
    patch = copy.read_text(encoding="utf-8")
    assert "+bright" in patch and "+nobody added me" in patch

    assert talk.press(question.id, "yes") == "accepted"
    await talk.hears("It is in.")
    assert question_of(talk.ada) is None
    assert tree.git("show", "main:shade.txt") == "nobody added me"
    await talk.engine.shutdown()


async def test_an_answer_in_the_chat_closes_the_question(tmp_path):
    talk = _Talk(tmp_path)
    await talk.begin(_ask(title="Ship it?"), "Handed in.", "unused")
    await talk.say("go")
    question = await talk.asked("Ship it?")
    await talk.rests()
    name = question.id.split("-")[0]
    talk.llm.script[2:] = ScriptedLLM(
        ["When?", _ask(id=name, close="ship it"), "Fine."]
    ).script
    await talk.say("hm")
    await talk.hears("When?")
    assert f"Your question {name}" in str(talk.llm.call_log[2])
    await talk.rests()
    await talk.say("OK")
    await talk.hears("Fine.")
    assert str(talk.llm.call_log[3]).count(f"Your question {name}") == 1
    assert talk.questions() == []
    await talk.rests()

    # Of two that are open the creature is told both: it knows which one is meant.
    talk.llm.script[5:] = ScriptedLLM(
        [_ask(title="Cut it?"), _ask(title="Fold it?"), "Asked.", "unused"]
    ).script
    await talk.say("and then")
    ids = [(await talk.asked(one)).id.split("-")[0] for one in ("Cut it?", "Fold it?")]
    await talk.rests()
    # The id alone, given as what closes it, says enough.
    closing = [_ask(id=ids[0], close="yes, cut and fold"), _ask(close=ids[1])]
    talk.llm.script[8:] = ScriptedLLM([*closing, "Both."]).script
    await talk.say("yes, both")
    await talk.hears("Both.")
    before, now = talk.llm.call_log[7:9]
    new = str([message for message in now if message not in before])
    assert all(one in new for one in ids)
    assert talk.questions() == []
    await talk.rests()

    # A bare no starts no turn; the creature reads it with the next message.
    talk.llm.script[11:] = ScriptedLLM(
        [_ask(title="Print it?"), "Asked.", "I see.", _ask(title="Bind it?"), "Asked."]
    ).script
    await talk.say("go on")
    question = await talk.asked("Print it?")
    await talk.rests()
    assert talk.press(question.id, "no") == "accepted"
    await asyncio.sleep(0)
    assert talk.ada.turn_status()["state"] not in ("running", "waiting")
    await talk.say("what now?")
    assert "no, or not now" in str(talk.llm.call_log[-1])

    # A branch without the question does not ask it.
    await talk.say("the binding")
    await talk.asked("Bind it?")
    await talk.rests()
    talk.llm.script.append(ScriptedLLM(["Never mind."]).script[0])
    await talk.ada.agent.regenerate_last_response()
    await talk.hears("Never mind.")
    assert talk.questions() == []
    await talk.engine.shutdown()
