"""``llm/anthropic/pairing.py``: one result directly behind every tool call."""

from copy import deepcopy

import pytest

from kohakuterrarium.llm.anthropic.pairing import (
    SYNTHETIC_TOOL_RESULT_TEXT,
    fix_anthropic_tool_block_pairing,
)


def text(words):
    return {"type": "text", "text": words}


def use(name):
    return {"type": "tool_use", "id": name, "name": f"tool-{name}", "input": {}}


def result(name, content="out"):
    return {"type": "tool_result", "tool_use_id": name, "content": content}


def missing(name):
    content = f"[tool-{name}] {SYNTHETIC_TOOL_RESULT_TEXT}"
    return {**result(name, content), "is_error": True}


def user(*content):
    return {"role": "user", "content": list(content)}


def assistant(*content):
    return {"role": "assistant", "content": list(content)}


ASK = {"role": "user", "content": "what about Y?"}
SAY = {"role": "assistant", "content": "a turn"}

PAIRS = {
    "nothing": ([], []),
    "whole pairs": (
        [assistant(use("a")), user(result("a")), assistant(use("b")), user(result("b"))]
        + [assistant(text("done"))],
        [assistant(use("a")), user(result("a")), assistant(use("b")), user(result("b"))]
        + [assistant(text("done"))],
    ),
    "one of two results is missing": (
        [assistant(use("a"), use("b")), user(result("a"))],
        [assistant(use("a"), use("b")), user(result("a"), missing("b"))],
    ),
    "the call is the last thing": (
        [assistant(use("a"))],
        [assistant(use("a")), user(missing("a"))],
    ),
    "the result stands behind words of the user": (
        [assistant(use("a")), ASK, user(result("a"))],
        [assistant(use("a")), user(result("a")), ASK],
    ),
    "a result without a call": (
        [user(result("ghost")), user(text("hi"), result("ghost")), SAY],
        [user(text("hi")), SAY],
    ),
    "a result that comes three times": (
        [ASK, assistant(use("a")), user(result("a")), SAY, user(result("a")), SAY]
        + [user(result("a"), text("hi"))],
        [ASK, assistant(use("a")), user(result("a")), SAY, SAY, user(text("hi"))],
    ),
    "two results that come twice": (
        [assistant(use("a"), use("b")), user(result("a"), result("b")), SAY]
        + [user(result("b"), result("a"))],
        [assistant(use("a"), use("b")), user(result("a"), result("b")), SAY],
    ),
    "a call that comes twice": (
        [assistant(use("a")), user(result("a")), SAY]
        + [assistant(use("a")), user(result("a")), ASK],
        [assistant(use("a")), user(result("a")), SAY, ASK],
    ),
    "a call that comes twice beside a new one": (
        [assistant(use("a")), user(result("a"))]
        + [assistant(text("I look"), use("a"), use("b"))]
        + [user(result("a"), result("b", "new"))],
        [assistant(use("a")), user(result("a"))]
        + [assistant(text("I look"), use("b")), user(result("b", "new"))],
    ),
    "a call twice in one message": (
        [assistant(use("a"), use("a")), user(result("a"))],
        [assistant(use("a")), user(result("a"))],
    ),
}


@pytest.mark.parametrize("case", PAIRS)
def test_every_call_has_its_one_result(case):
    held, sent = PAIRS[case]
    before = deepcopy(held)
    fixed = fix_anthropic_tool_block_pairing(held)
    assert fixed == sent
    assert fix_anthropic_tool_block_pairing(fixed) == sent
    assert held == before
