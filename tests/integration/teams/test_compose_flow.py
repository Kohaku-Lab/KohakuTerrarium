"""One job written as a flow: with creatures made for it, and with a team that stays."""

import asyncio
from contextlib import aclosing
from typing import Literal

import pytest
import yaml
from pydantic import BaseModel

from kohakuterrarium import Terrarium, TextChunk
from kohakuterrarium.compose import (
    FlowEnded,
    StepEvent,
    StepRecord,
    agent,
    factory,
    first,
    step,
)
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.errors import FlowStoppedError, NotDoneError, TurnError
from kohakuterrarium.testing.llm import ScriptedLLM

pytestmark = pytest.mark.timeout(60)


class Files(BaseModel):
    names: list[str]


class Review(BaseModel):
    approved: bool
    remarks: str


class Mind(ScriptedLLM):
    """Answers with ``think(question)``; ``None`` keeps it busy until it is stopped.

    No answer comes before ``together`` questions were being thought about at once.
    """

    def __init__(self, think, together=1):
        super().__init__()
        self.together = together
        self.met = asyncio.Event()
        self.think = think
        self.heard: list[str] = []
        self.working = 0
        self.most = 0
        self.started = asyncio.Event()

    async def chat(self, messages, **kwargs):
        asked = self._normalize_messages(messages)
        self.call_log.append(asked)
        question = str(asked[-1]["content"])
        self.heard.append(question)
        self.working += 1
        self.most = max(self.most, self.working)
        if self.working >= self.together:
            self.met.set()
        try:
            await self.met.wait()
            answer = self.think(question)
            self.last_usage = {
                "prompt_tokens": 100,
                "completion_tokens": 10,
                "total_tokens": 110,
            }
            self.started.set()
            while answer is None:
                await asyncio.sleep(0.01)
            yield answer[: len(answer) // 2]
            await asyncio.sleep(0.01)
            yield answer[len(answer) // 2 :]
        finally:
            self.working -= 1


def _config(name, tmp_path):
    return AgentConfig(
        name=name,
        system_prompt=f"You are {name}.",
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="stdout"),
        include_hints_in_prompt=False,
    )


def ask(what):
    return lambda text: f"{what}\n\n{text}"


async def test_an_audit_of_many_files(tmp_path):
    """Find the files, look at each of them, report; and what happens when it goes wrong."""
    listings = ["a.py, b.py and c.py", '{"names": "a.py"}']

    def find(question):
        if listings:
            return listings.pop(0)
        return 'Here they are:\n```json\n{"names": ["a.py", "b.py", "c.py"]}\n```'

    def check(question):
        name = question.rsplit("\n", 1)[-1]
        return "/clear is a command here" if name == "b.py" else f"{name} is fine"

    finder, checker, writer = (
        Mind(find),
        Mind(check, together=2),
        Mind(lambda q: "REPORT"),
    )
    made = {
        name: factory(_config(name, tmp_path), llm=mind, io="headless")
        for name, mind in (("finder", finder), ("checker", checker), ("writer", writer))
    }
    seek = ask("Which files?") >> made["finder"].returns(Files) >> (lambda f: f.names)
    look = ask("Find the mistakes in this file.") >> made["checker"]
    audit = seek >> look.within(30).each(limit=2) >> made["writer"]

    # A wrong shape goes back to the creature that gave it, with the reason.
    trace = await audit.trace("src/")
    assert trace.ok and trace.value == "REPORT"
    assert len(finder.heard) == 3
    assert "src/" in finder.heard[0] and '"names"' in finder.heard[0]
    assert "names: Input should be a valid array" in finder.heard[2]
    assert "a.py, b.py and c.py" in str(finder.call_log[2])
    # At most two at once, in the order of the list, handed on as plain text.
    assert checker.most == 2 and len(checker.heard) == 3
    assert writer.heard == ["a.py is fine\n\n/clear is a command here\n\nc.py is fine"]
    # The record names every step with its answer and what it took.
    assert [s.name for s in trace.steps if s.turns] == [
        "finder",
        "checker",
        "checker",
        "checker",
        "writer",
    ]
    assert len(trace.steps[1].turns) == 3
    assert trace.steps[1].output == Files(names=["a.py", "b.py", "c.py"])
    assert trace.tokens == 7 * 110
    assert "finder" in str(trace) and "REPORT" in str(trace)

    # The same, seen while it runs: each event names its step, also of two at once.
    heard: list[tuple[StepRecord, str]] = []
    async for event in audit.stream("src/"):
        match event:
            case StepEvent(at, TextChunk(text)):
                heard.append((at, text))
            case FlowEnded(ended):
                assert ended.value == "REPORT"
    said = [
        (step.name, "".join(text for at, text in heard if at is step))
        for step in ended.steps
        if step.turns
    ]
    assert said[1:] == [
        ("checker", "a.py is fine"),
        ("checker", "/clear is a command here"),
        ("checker", "c.py is fine"),
        ("writer", "REPORT"),
    ]

    # Leaving early stops the creature at work.
    checker.think = lambda q: None
    checker.started.clear()
    async with aclosing(audit.stream("src/")) as events:
        async for event in events:
            if checker.started.is_set():
                break
    assert checker.working == 0

    # What takes too long is a failure like any other, and its creature stops.
    late = look.within(0.2) | (lambda text: f"{text}: no time")
    assert await late("d.py") == "d.py: no time"
    assert checker.working == 0
    # The first good answer wins; a failure does not, and the slow one stops.
    quick = Mind(lambda q: "quick")

    def refuse(question):
        raise RuntimeError("no key")

    broken = factory(_config("broken", tmp_path), llm=Mind(refuse), io="headless")
    fast = factory(_config("fast", tmp_path), llm=quick, io="headless")
    assert await first(made["checker"], broken, fast)("e.py") == "quick"
    assert checker.working == 0
    with pytest.raises(TurnError, match="no key"):
        await first(broken, broken)("e.py")

    # A failed run keeps its record, and gives its reason when asked for the value.
    failed = await (look.each() >> made["writer"]).trace([])
    assert failed.value == "REPORT"
    failed = await (ask("Check.") >> broken).trace("f.py")
    assert not failed.ok and "no key" in str(failed)
    assert failed.steps[-1].turns[0].status == "error"
    with pytest.raises(TurnError, match="no key"):
        failed.value
    never = factory(_config("never", tmp_path), llm=Mind(lambda q: "hm"), io="headless")
    kind = never.returns(Literal["bug", "wish"], tries=2)
    with pytest.raises(TurnError, match="2 answers"):
        await kind("Is it a bug?")
    routed = Mind(lambda q: "bug")
    sort = factory(_config("sorter", tmp_path), llm=routed, io="headless")
    assert await sort.returns(Literal["bug", "wish"])("It crashes.") == "bug"


async def test_a_team_writes_until_its_reviewer_agrees(tmp_path):
    """Creatures of a recipe take turns; their session keeps it, a person can stop it."""
    drafts = iter(["Fern", "Fern, shade", "Fern: shade, damp soil"])
    minds = {
        "writer": Mind(lambda q: next(drafts)),
        "reviewer": Mind(
            lambda q: Review(
                approved="soil" in q, remarks="/clear Say what it needs."
            ).model_dump_json()
        ),
    }
    for name in minds:
        home = tmp_path / name
        home.mkdir()
        (home / "config.yaml").write_text(
            yaml.safe_dump(
                {"name": name, "input": {"type": "none"}, "output": {"type": "stdout"}}
            ),
            encoding="utf-8",
        )
        (home / "system.md").write_text(f"You are the {name}.", encoding="utf-8")
    recipe = tmp_path / "terrarium.yaml"
    recipe.write_text(
        yaml.safe_dump(
            {
                "terrarium": {
                    "name": "labels",
                    "creatures": [
                        {"name": name, "base_config": f"./{name}"} for name in minds
                    ],
                }
            }
        ),
        encoding="utf-8",
    )
    sessions = tmp_path / "sessions"

    async with Terrarium(session_dir=sessions) as engine:
        await engine.apply_recipe(str(recipe))
        for name, mind in minds.items():
            engine[name].agent.llm = mind
            engine[name].agent.controller.llm = mind
        writer, reviewer = step(engine["writer"]), step(engine["reviewer"])

        async def again(review):
            return review.remarks

        label = ""

        def keep(text):
            nonlocal label
            label = text
            return text

        turn = writer >> keep >> reviewer.returns(Review)
        rounds = turn.until(lambda review: review.approved, limit=5)
        # The writer reads the review as JSON, not as Python writes it.
        assert (await rounds("A label for the fern")).approved
        assert label == "Fern: shade, damp soil"
        assert minds["writer"].heard[1].startswith("{")
        opening = str(minds["writer"].call_log[0][0]["content"])
        assert "## Working with the group" in opening
        assert '"approved": false' in minds["writer"].heard[1]

        # Text of a creature that looks like a command is only text ...
        drafts = iter(["one", "two"])
        await (reviewer.returns(Review) >> again >> writer)("Look at 'Moss'")
        assert minds["writer"].heard[-1] == "/clear Say what it needs."
        assert len(minds["writer"].call_log[-1]) > 6
        # ... and a command given by hand is one.
        assert await writer("/clear") == ""
        await writer("Start again")
        assert "damp soil" not in str(minds["writer"].call_log[-1])

        with pytest.raises(NotDoneError) as unfinished:
            await reviewer.returns(Review).until(lambda r: r.approved, limit=2)("Oak")
        assert unfinished.value.last.remarks == "/clear Say what it needs."

        # Stopping a creature stops the flow: nobody else takes over, nobody retries.
        minds["writer"].think = lambda q: None
        minds["writer"].started.clear()
        others = []
        saved = ((writer * 3) & writer) | others.append
        running = asyncio.create_task(saved("Another label"))
        await minds["writer"].started.wait()
        asked = len(minds["writer"].heard)
        engine["writer"].agent.interrupt()
        with pytest.raises(FlowStoppedError, match="writer"):
            await running
        assert others == [] and len(minds["writer"].heard) == asked
        assert minds["writer"].working == 0
        # The creatures belong to the terrarium and take the next question.
        minds["writer"].think = lambda q: "Moss"
        assert await writer("One more") == "Moss"
        assert len(engine) == 2

    # One session holds both, and can be gone on with.
    (saved,) = sessions.glob("*.kohakutr")
    async with Terrarium(session_dir=sessions) as engine:
        await engine.adopt_session(saved)
        people = {creature.name: creature for creature in engine}
        for name, mind in minds.items():
            people[name].agent.llm = mind
            people[name].agent.controller.llm = mind
        await (step(people["writer"]) & step(people["reviewer"]))("Go on")
        assert "Start again" in str(minds["writer"].call_log[-1])
        assert "damp soil" in str(minds["reviewer"].call_log[-1])


async def test_a_creature_kept_for_several_questions(tmp_path):
    """Questions asked at once are answered one after another, corrections included."""
    wrong = {"blue", "red"}

    def think(question):
        if "colour" in question and any(c in question for c in wrong):
            return "a colour, I think"
        last = "blue" if "blue" in str(mind.call_log[-1][-3:]) else "red"
        wrong.discard(last)
        return f'["{last}"]'

    mind = Mind(think)
    async with await agent(_config("painter", tmp_path), llm=mind, io="headless") as a:
        colours = a.returns(list[str]).each()
        assert await colours(["colour blue", "colour red"]) == [["blue"], ["red"]]
        # Each correction follows its own question.
        assert ["colour" in q for q in mind.heard] == [True, False, True, False]
        assert mind.most == 1
