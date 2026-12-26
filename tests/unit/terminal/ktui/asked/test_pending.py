"""Unit tests for :mod:`kohakuterrarium.terminal.ktui.asked.pending`."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.terminal.ktui.asked.pending import (
    LATER,
    Pending,
    clip_rows,
)


def _pending(kind: str = "confirm", timeout_s=None, **payload) -> Pending:
    event = OutputEvent(type=kind, id="e1", payload=payload, timeout_s=timeout_s)
    return Pending(event, None, SimpleNamespace(name="probe"))


def _rows(pending: Pending) -> list[str]:
    return [i["value"] for i in pending.dialog(False).items]


def _options(*ids: str) -> list[dict]:
    return [{"id": i, "label": i.title()} for i in ids]


DOCS = {"id": "docs", "style": "link"}


@pytest.mark.parametrize(
    "asked, rows",
    [
        ({"kind": "card", "actions": _options("go", "edit")}, [LATER, "go", "edit"]),
        ({"kind": "card", "actions": [*_options("deny"), DOCS]}, ["deny", LATER]),
        ({"prompt": "Sure?"}, ["cancel", "confirm", LATER]),
    ],
    ids=["no answer declines", "a link is no answer", "yes or no"],
)
def test_the_answers_begin_with_one_that_allows_nothing(asked, rows):
    assert _rows(_pending(**asked)) == rows


def test_a_card_of_a_plugin_says_its_fields_too():
    fields = [{"label": "Cost", "value": "3 USD"}, {"label": "Runs", "value": 2}]
    said = _pending("card", title="T", body="**Go** on?", fields=fields).about
    assert said.startswith("Go on?") and "3 USD" in said and "Runs" in said


def test_a_question_the_title_cuts_is_whole_in_the_body():
    long = _pending(prompt="First line\nsecond line", detail="rm -rf build")
    assert long.title == "First line"
    assert long.body == "second line\nrm -rf build"
    assert _pending(prompt="Allow?", detail="ls").body == "ls"
    words = " ".join(f"word{n}" for n in range(30))
    wide = _pending(prompt=words)
    whole = wide.title.removesuffix("…") + wide.body.removeprefix("…")
    assert whole.replace(" ", "") == words.replace(" ", "")


@pytest.mark.parametrize(
    "text, width, rows, expected",
    [
        ("", 10, 3, ("", 0)),
        ("a\nb\nc", 10, 3, ("a\nb\nc", 0)),
        ("a\nb\nc", 10, 2, ("a\nb", 1)),
        # a wrapped line counts the rows it takes; the one that does not fit is cut
        ("x" * 25, 10, 3, ("x" * 25, 0)),
        ("a\n" + "x" * 25, 10, 2, ("a\n" + "x" * 9 + "…", 1)),
        ("中" * 10, 10, 1, ("中" * 4 + "…", 1)),
    ],
)
def test_clip_rows_counts_what_the_screen_shows(text, width, rows, expected):
    assert clip_rows(text, width, rows) == expected
