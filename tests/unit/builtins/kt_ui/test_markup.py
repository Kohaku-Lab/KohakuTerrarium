"""kt.ui inline markup beyond the shared conformance file: a block that is still being
written, a block that is damaged, and expressions written back as text."""

import json
import random
from pathlib import Path

import pytest

from kohakuterrarium.builtins.kt_ui.expr import evaluate, parse
from kohakuterrarium.builtins.kt_ui.fallback import render_fallback
from kohakuterrarium.builtins.kt_ui.markup import read_block, split_message
from kohakuterrarium.builtins.kt_ui.markup.values import unparse
from kohakuterrarium.builtins.kt_ui.salvage import drawable

FIXTURE = Path(__file__).resolve().parents[3] / "fixtures" / "kt_ui_markup.json"
BLOCKS = [c["source"] for c in json.loads(FIXTURE.read_text("utf-8"))["convert"]]
REPLY = (
    'Before\n\n<ui>\n<card title="A">\n<html><b>x</b></html>\n<text>one</text>\n'
    "</card>\n</ui>\n\nAfter **that**.\n\n<ui>\n<badge>b</badge>\n</ui>\n\nEnd."
)


def _damaged(source: str, rng: random.Random) -> str:
    for _ in range(3):
        at = rng.randrange(3, max(4, len(source)))
        source = source[:at] + source[at + rng.choice((1, 1, 2, 6)) :]
    return source


def test_a_block_with_pieces_missing_never_raises_and_is_drawn_as_text():
    """A mistake nobody thought of must not take the reply with it."""
    rng = random.Random(7)
    for source in BLOCKS:
        for text in (_damaged(source, rng), source[: rng.randrange(4, len(source))]):
            spec = read_block(text).spec
            shown = drawable(spec)
            assert (shown is None) == ("root" not in spec), text
            if shown is not None:
                render_fallback(shown)


@pytest.mark.timeout(30)
@pytest.mark.parametrize(
    "inside",
    [
        "<card>" * 3000,
        "<ul><li>" * 3000,
        "<each items={[1]}>" * 3000,
        "<text>{" + "(" * 9000 + "1" + ")" * 9000 + "}</text>",
        "<text>" + "<a href=" * 5000 + "</text>",
        "<text>" + "{ " * 20000 + "</text>",
        "<text " + "<b " * 20000 + "</text>",
    ],
    ids=["cards", "lists", "each", "brackets", "links", "braces", "tags"],
)
def test_a_block_that_repeats_itself_is_shown_soon(inside):
    """Fault: a model that repeats itself stops the reply, or KT for minutes."""
    source = f"<ui>{inside}</ui>"
    split_message(source)
    shown = drawable(read_block(source).spec)
    assert shown is None or render_fallback(shown)


@pytest.mark.parametrize("source", ["<ui><html><b>x</b></ui>", "<ui><card></ui>"])
def test_the_words_after_an_unclosed_component_stay_outside(source):
    text = f"{source}\n\nWords.\n\n## More"
    first, rest = split_message(text)
    assert first["kind"] == "ui" and rest["text"] == "\n\nWords.\n\n## More"


def test_a_finished_block_does_not_change_while_the_reply_goes_on():
    """The id of a block is made of its source: another source loses what the user set."""
    final = [s["source"] for s in split_message(REPLY) if s["kind"] == "ui"]
    for end in range(len(REPLY)):
        parts = split_message(REPLY[:end], final=False)
        closed = [s["source"] for s in parts if s["kind"] == "ui" and s["closed"]]
        assert closed == final[: len(closed)], REPLY[:end]
        said = "".join(s["text"] for s in parts if s["kind"] == "markdown")
        assert "</" not in said, REPLY[:end]


@pytest.mark.parametrize(
    ("source", "drawn"),
    [
        ("<ui><text>Total {fmt(", {"type": "text", "value": "Total"}),
        (
            '<ui><stat label="A" value="1"/><diagram>graph',
            {"type": "stat", "label": "A", "value": "1"},
        ),
        ("<ui><html><div>half", {"type": "html", "source": ""}),
        ("<ui><table rows={[[1], [2", None),
        ("<ui><badge>a</badge>\n<sel", {"type": "badge", "value": "a"}),
        ("<ui><badge>a</badge>\n<tabs>\n<tab", {"type": "badge", "value": "a"}),
        ('<ui><chart kind="bar"', None),
    ],
)
def test_a_block_still_being_written(source, drawn):
    assert read_block(source, streaming=True).spec.get("root") == drawn


EXPRESSIONS = [
    "1 + 2 * 3",
    "-(a) + +b",
    "not a and b or c",
    "a ? 'yes' : \"no\"",
    "{k: [1, 2.5, true, null], 'a b': x.y[0]}",
    "fmt(sum([a, b]), 2)",
    "a ** 2 >= 4",
    "[a, b].map((v, i) => v * i + a)",
]


@pytest.mark.parametrize("source", EXPRESSIONS)
def test_unparse_keeps_meaning(source):
    scope = {"a": 2, "b": 3, "c": False, "x": {"y": [7]}}
    node = parse(source)
    assert evaluate(unparse(node), scope) == evaluate(node, scope)
