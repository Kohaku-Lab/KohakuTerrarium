"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.pending`."""

import re
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.ktui.pending import (
    LATER,
    SHOW_ALL,
    Pending,
    clip_rows,
)
from kohakuterrarium.modules.output.event import OutputEvent


def _pending(kind: str = "confirm", timeout_s=None, **payload) -> Pending:
    event = OutputEvent(type=kind, id="e1", payload=payload, timeout_s=timeout_s)
    return Pending(event, None, SimpleNamespace(name="probe"))


def _rows(pending: Pending, clipped: bool = False) -> list[str]:
    return [i["value"] for i in pending.dialog(clipped).items]


def _options(*ids: str) -> list[dict]:
    return [{"id": i, "label": i.title()} for i in ids]


def test_an_approval_opens_on_the_declining_answer():
    pending = _pending(
        prompt="Allow?", options=_options("allow_once", "allow_session", "deny")
    )
    dialog = pending.dialog(False)
    assert [i["value"] for i in dialog.items] == [
        "deny",
        "allow_once",
        "allow_session",
        LATER,
    ]
    assert dialog.dock == "input"
    # no row is preselected otherwise, and no name can be reached by typing
    assert not any(i.get("current") for i in dialog.items)
    assert not any(ch.isalnum() for i in dialog.items for ch in i["label"])


def test_an_approval_without_a_declining_answer_opens_on_later():
    assert _rows(_pending("card", title="Plan", actions=_options("go", "edit"))) == [
        LATER,
        "go",
        "edit",
    ]


def test_a_bare_confirm_is_yes_or_no_starting_at_no():
    assert _rows(_pending(prompt="Sure?")) == ["cancel", "confirm", LATER]


def test_link_actions_of_a_card_are_not_answers():
    actions = [*_options("deny"), {"id": "docs", "style": "link"}]
    assert _rows(_pending("card", title="T", actions=actions)) == ["deny", LATER]


def test_a_card_of_a_plugin_says_its_fields_too():
    fields = [{"label": "Cost", "value": "3 USD"}, {"label": "Runs", "value": 2}]
    said = _pending("card", title="T", body="**Go** on?", fields=fields).about
    assert said.startswith("Go on?") and "3 USD" in said and "Runs" in said


def test_a_clipped_question_offers_the_whole_of_it_last():
    assert _rows(_pending(options=_options("deny", "ok")), clipped=True)[-1] == SHOW_ALL


def test_a_selection_keeps_its_default_and_searchable_names():
    single = _pending(
        "selection", prompt="Pick", options=_options("red", "blue"), default="blue"
    ).dialog(False)
    assert [(i["label"], i["current"]) for i in single.items] == [
        ("Red", False),
        ("Blue", True),
    ]
    multi = _pending(
        "selection", options=_options("red", "blue"), multi=True, default=["red"]
    ).dialog(False)
    assert multi.multi and [i["checked"] for i in multi.items] == [True, False]


def test_a_text_question_is_a_prompt():
    dialog = _pending("ask_text", prompt="Name?", default="x").dialog(False)
    assert dialog.kind == "prompt" and dialog.value == "x"
    assert dialog.question.startswith("Name?")


def test_a_question_the_title_cuts_is_whole_in_the_body():
    long = _pending(prompt="First line\nsecond line", detail="rm -rf build")
    assert long.title == "First line"
    assert long.body == "second line\nrm -rf build"
    assert _pending(prompt="Allow?", detail="ls").body == "ls"
    words = " ".join(f"word{n}" for n in range(30))
    wide = _pending(prompt=words)
    whole = wide.title.removesuffix("…") + wide.body.removeprefix("…")
    assert whole.replace(" ", "") == words.replace(" ", "")


def test_the_deadline_is_a_clock_time():
    assert _pending(prompt="x").deadline() == ""
    assert re.fullmatch(
        r"\d\d:\d\d:\d\d", _pending(prompt="x", timeout_s=60).deadline()
    )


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
