"""What a creature reads of a value, how its answer is read, and what counts as none."""

from dataclasses import dataclass
from typing import Literal

import pytest
from pydantic import BaseModel

from kohakuterrarium.builtins.inputs.cli import NonBlockingCLIInput
from kohakuterrarium.compose import agent, factory, pure
from kohakuterrarium.compose.agent import CreatureStep, as_text
from kohakuterrarium.compose.form import AnswerForm
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.core.turn import TurnEnded, TurnResult
from kohakuterrarium.errors import TurnError
from kohakuterrarium.testing.llm import ScriptedLLM


class Person(BaseModel):
    name: str
    age: int = 0


@dataclass
class Note:
    text: str


@pytest.mark.parametrize(
    "value, read",
    [
        ("/as it is ", "/as it is "),
        (("one", "two\nlines"), "one\n\ntwo\nlines"),
        ([("a", "b"), "c"], "a\n\nb\n\nc"),
        ({"名": [1, True]}, '{\n  "名": [\n    1,\n    true\n  ]\n}'),
        (Person(name="Bo"), '{\n  "name": "Bo",\n  "age": 0\n}'),
        ([Note("x")], '{\n  "text": "x"\n}'),
        ({"when": object}, None),
        (42, "42"),
    ],
)
def test_what_a_creature_reads(value, read):
    text = as_text(value)
    assert text == read if read is not None else "object" in text


@pytest.mark.parametrize(
    "kind, text, value",
    [
        (Person, '{"name": "Bo"}', Person(name="Bo")),
        (Person, 'Sure:\n```json\n{"name": "Bo"}\n```\nDone.', Person(name="Bo")),
        (Person, 'I looked. {"name": "Bo", "age": 3} Good?', Person(name="Bo", age=3)),
        (list[Person], 'All:\n[{"name": "Bo"}]', [Person(name="Bo")]),
        (dict[str, int], '```\n{"a": 1}\n```', {"a": 1}),
        (Literal["bug", "wish"], '"bug"', "bug"),
        (Literal["bug", "wish"], "wish", "wish"),
        (int, "7", 7),
        (str, 'plain, with {"a": 1}', 'plain, with {"a": 1}'),
    ],
)
def test_an_answer_is_found_in_the_text(kind, text, value):
    assert AnswerForm(kind).read(text) == value


@pytest.mark.parametrize(
    "kind, text, said",
    [
        (Person, "Bo, I think", "not valid JSON"),
        (Person, '{"name": "Bo", "age": "old"}', "age: "),
        (Person, 'Here: ```json\n{"age": 1}\n```', "name: Field required"),
        # Half an answer is none, whatever is inside it.
        (Person, '{"boss": {"name": "Bo"}', "not valid JSON"),
        (list[Person], '{"name": "Bo"}', "valid array"),
        (Literal["bug", "wish"], "It is a bug.", "not valid JSON"),
    ],
)
def test_what_does_not_fit_is_said(kind, text, said):
    with pytest.raises(ValueError, match=said) as fault:
        AnswerForm(kind).read(text)
    assert "https://" not in str(fault.value)


class _Resting(CreatureStep):
    """A step whose creature ends every turn with ``result``."""

    name = "moss"
    _label = "moss"
    agent = pure

    def __init__(self, result):
        self.result = result

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return None

    def _asked(self):
        return self

    async def run_stream(self, message, **kwargs):
        yield TurnEnded(self.result)


@pytest.mark.parametrize(
    ("result", "reason"),
    [
        (TurnResult(status="stopped", text="half", error="refused"), "refused"),
        (TurnResult(status="stopped", text="half"), "a plugin ended"),
        (TurnResult(status="rejected"), "moss is paused or stopping"),
        (TurnResult(status="interrupted", text="half"), "moss: interrupted"),
    ],
)
async def test_a_turn_without_an_answer_is_a_failure(result, reason):
    with pytest.raises(TurnError, match=reason):
        await _Resting(result)("hi")
    assert await (_Resting(result) | (lambda text: f"else {text}"))("hi") == "else hi"


@pytest.mark.parametrize(
    "options, reads, prints",
    [({}, 0, 2), ({"io": "headless"}, 0, 0), ({"io": "config"}, 2, 2)],
    ids=["none", "headless", "config"],
)
async def test_a_piece_of_a_pipeline_does_not_read_the_keyboard(
    tmp_path, monkeypatch, capsys, options, reads, prints
):
    started = []

    async def start(self):
        started.append(self)
        self._running = True

    monkeypatch.setattr(NonBlockingCLIInput, "start", start)
    config = AgentConfig(
        name="moss",
        agent_path=tmp_path,
        input=InputConfig(type="cli_nonblocking"),
        output=OutputConfig(type="stdout"),
    )
    options = {**options, "llm": ScriptedLLM(["damp", "damp"])}
    assert await factory(config, **options)("hi") == "damp"
    async with await agent(config, **options) as persistent:
        assert await persistent("hi") == "damp"
    assert len(started) == reads
    assert capsys.readouterr().out.count("damp") == prints
