"""A call inside a sub-agent is found whole by its line, whatever format it was written in."""

import json

import pytest

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.modules.subagent.calls import call_line
from kohakuterrarium.studio.persistence.viewer.calls import call_inside

LONG = "a jar with a lid, " * 20
# The lines of the first two are the same: a line tells only how an argument begins.
GIVEN = [("grep", LONG + "one"), ("grep", LONG + "two"), ("glob", "*.md")]
ENDS = ["first\n\nand more", "second", "no"]


def native():
    calls = [
        {"id": f"c{at}", "function": {"name": name, "arguments": json.dumps(args)}}
        for at, (name, args) in enumerate((n, {"pattern": p}) for n, p in GIVEN)
    ]
    yield {"role": "assistant", "content": "I look.", "tool_calls": calls}
    for at, end in enumerate(ENDS):
        yield {"role": "tool", "tool_call_id": f"c{at}", "content": end}


def written(form: str):
    text = "\n".join(form.format(name=name, pattern=p) for name, p in GIVEN)
    yield {"role": "assistant", "content": f"I look.\n{text}"}
    words = ("OK", "OK", "ERROR")
    told = [
        f"## {name}_12ab34c{at} - {word}\n{end}"
        for at, ((name, _), word, end) in enumerate(zip(GIVEN, words, ENDS))
    ]
    yield {"role": "user", "content": "\n\n".join(told)}


@pytest.mark.parametrize(
    "answer",
    [
        native,
        lambda: written("[/{name}]\n@@pattern={pattern}\n[{name}/]"),
        lambda: written('<{name} pattern="{pattern}"></{name}>'),
    ],
    ids=["native", "bracket", "xml"],
)
def test_a_call_of_a_helper_is_found_whole_by_its_line(answer):
    messages = [{"role": "user", "content": "Find the jar."}, *answer()]
    for nth, (at, end) in enumerate(((0, ENDS[0]), (1, ENDS[1]))):
        name, pattern = GIVEN[at]
        call = call_inside(
            messages, line=call_line(name, {"pattern": pattern}), nth=nth
        )
        assert (call["name"], call["args"]) == (name, {"pattern": pattern})
        assert call["output"] == end
    other = call_inside(messages, line="pattern=*.md")
    assert (other["name"], other["output"]) == ("glob", ENDS[2])
    with pytest.raises(NotFoundError):
        call_inside(messages, line="pattern=*.txt")
