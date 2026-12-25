"""Unit tests for :mod:`kohakuterrarium.builtins.tools.canvas.call`."""

import json

import pytest

from kohakuterrarium.builtins.tools.canvas.call import parse_call, shortened_arguments

EDITS = [{"find": "a", "replace": "b"}]


@pytest.mark.parametrize(
    "former, expected",
    [
        (
            {"title": "T", "html": "<p>", "surface": "chat"},
            {"action": "make", "kind": "page", "content": "<p>", "surface": "chat"},
        ),
        ({"title": "T", "path": "a/Page.HTML"}, {"action": "make", "kind": "page"}),
        ({"path": "shot.png"}, {"action": "make", "kind": "image"}),
        ({"path": "x.md", "title": "T"}, {"action": "make", "kind": "doc"}),
        ({"path": "x.rs", "title": "T"}, {"action": "make", "kind": "code"}),
        (
            {"update": "w_1", "patch": EDITS},
            {"action": "edit", "pearl": "w_1", "edits": EDITS},
        ),
        (
            {"update": "w_1", "patch": json.dumps(EDITS)},
            {"action": "edit", "pearl": "w_1", "edits": EDITS},
        ),
        (
            {"pearl": "w_1", "edits": "[", "content": json.dumps(EDITS)[1:]},
            {"action": "edit", "edits": EDITS, "content": None},
        ),
        ({"update": "w_1", "wait_for": ["ok"]}, {"action": "edit", "pearl": "w_1"}),
        (
            {"title": "T", "html": "<p>", "update": "", "read": "", "patch": []},
            {"action": "make", "kind": "page", "content": "<p>", "pearl": ""},
        ),
        (
            {"update": "w_1", "data": {"n": 1}, "timeout_s": "2.5"},
            {"action": "edit", "pearl": "w_1", "data": {"n": 1}, "timeout_s": 2.5},
        ),
        ({"read": "w_1"}, {"action": "read", "pearl": "w_1", "edits": None}),
        ({"pearl": "w_1"}, {"action": "read", "pearl": "w_1"}),
        ({}, {"action": "read", "pearl": ""}),
    ],
)
def test_calls_without_an_action_say_what_they_mean(former, expected):
    call = parse_call(former)
    assert {name: getattr(call, name) for name in expected} == expected


def test_unused_arguments_sent_empty_count_as_absent():
    call = parse_call(
        {
            "action": "edit",
            "pearl": "p_1",
            "title": "",
            "content": "",
            "path": "",
            "edits": EDITS,
            "version": "3",
            "wait_for": [],
            "surface": "",
            "data": None,
        }
    )
    assert call.edits == EDITS and call.version == 3 and call.content is None
    waiting = parse_call({"action": "edit", "pearl": "p", "content": "", "edits": []})
    assert not waiting.changes and not waiting.new_text


@pytest.mark.parametrize(
    "args, message",
    [
        ({"action": "paint"}, "action must be one of"),
        ({"action": "make", "title": "T"}, "make needs a kind"),
        ({"action": "make", "kind": "video"}, "make needs a kind"),
        ({"action": "edit", "content": "x"}, "edit needs the id"),
        ({"action": "make", "kind": "doc", "content": 3}, "content must be text"),
        ({"action": "read", "pearl": "p", "version": "new"}, "version number"),
        ({"action": "edit", "pearl": "p", "edits": "zz"}, "JSON list"),
        ({"action": "make", "kind": "doc", "content": "x", "path": "y"}, "not both"),
        ({"action": "edit", "pearl": "p", "content": "x", "edits": EDITS}, "not both"),
        ({"action": "make", "kind": "page", "surface": "toast"}, "surface"),
        ({"action": "edit", "pearl": "p", "wait_for": "done"}, "wait_for"),
    ],
)
def test_what_is_wrong_is_said(args, message):
    with pytest.raises(ValueError, match=message):
        parse_call(args)


def test_old_calls_shrink_once_and_the_placeholder_is_no_content():
    made = {"action": "make", "kind": "doc", "title": "x", "content": "a" * 3000}
    short = shortened_arguments(made)
    assert short["title"] == "x" and "3 KB" in short["content"]
    assert shortened_arguments(short) is None
    long = [*EDITS, {"old": "o" * 400, "new": "n" * 400}]
    edited = shortened_arguments({"action": "edit", "pearl": "p_1", "edits": long})
    assert "edits" not in edited and "pearl=p_1" in edited["content"]
    former = shortened_arguments({"update": "w_1", "patch": long})
    assert "patch" not in former and "pearl=w_1" in former["html"]
    # The words in its place would take as many tokens as a small change.
    small = {"action": "edit", "pearl": "p_1", "edits": EDITS}
    assert shortened_arguments(small) is None
    assert shortened_arguments({"action": "read", "pearl": "p_1"}) is None
    recorded = "[app document (3 KB) omitted after compaction]"
    assert shortened_arguments({"title": "x", "html": recorded}) is None
    for args in (short, edited, former, {"title": "x", "html": recorded}):
        with pytest.raises(ValueError, match="placeholder"):
            parse_call(args)
