"""Unit tests for :mod:`kohakuterrarium.builtins.tools.view.replies`."""

import pytest

from kohakuterrarium.builtins.tools.view.replies import (
    UNAVAILABLE,
    VIEW_UNAVAILABLE,
    describe_result,
    describe_views,
)

PROPOSAL = {"view": "v", "action": "a", "args": {"value": True}, "revision": 7}
VIEW = {
    "id": "session.trace:alice",
    "title": "Trace",
    "revision": 7,
    "state": {"errors_only": False},
    "actions": [{"name": "set_errors_only", "args": {"value": "boolean"}}],
}


def _with(**changes):
    return {"views": [{**VIEW, **changes}]}


def _action(**changes):
    return _with(actions=[{**VIEW["actions"][0], **changes}])


@pytest.mark.parametrize(
    "data",
    [
        _with(revision=-1),
        _with(revision=2**53 + 1),
        _with(revision=float("nan")),
        _with(state={"errors_only": float("inf")}),
        _with(state={"nested": [1, float("-inf")]}),
        _with(id="v" * 201),
        _action(name="n" * 201),
        _action(args={f"k{i}": "boolean" for i in range(9)}),
        _with(state={f"k{i}": i for i in range(17)}),
    ],
    ids=[
        "negative-revision",
        "revision-over-2**53",
        "nan-revision",
        "inf-state",
        "nested-inf",
        "long-id",
        "long-action-name",
        "nine-action-args",
        "seventeen-state-keys",
    ],
)
def test_listing_rejects(data):
    assert describe_views(data) == UNAVAILABLE


@pytest.mark.parametrize(
    "data, expected",
    [
        (_with(revision=0), "revision 0"),
        (_with(revision=2**53), f"revision {2**53}"),
        (_with(id="v" * 200), '"' + "v" * 200 + '"'),
        (_action(args={f"k{i}": "boolean" for i in range(8)}), '"k7"'),
        (_with(state={f"k{i}": i for i in range(16)}), '"k15": 15'),
        (_with(title="t" * 300), '"' + "t" * 200 + '"'),
        (_with(state={"s": "x" * 300}), '"' + "x" * 200 + '"'),
    ],
    ids=[
        "revision-0",
        "revision-2**53",
        "id-at-bound",
        "eight-action-args",
        "sixteen-state-keys",
        "title-cut",
        "state-string-cut",
    ],
)
def test_listing_accepts(data, expected):
    out = describe_views(data)
    assert out != UNAVAILABLE and expected in out


@pytest.mark.parametrize(
    "data",
    [
        {"outcome": []},
        {"outcome": {}},
        {"outcome": None},
        {"outcome": "applied", "state": {"errors_only": True}, "revision": 7},
        {"outcome": "applied", "state": {"errors_only": True}, "revision": -1},
        {"outcome": "applied", "state": {"e": float("nan")}, "revision": 8},
        {"outcome": "stale", "state": {"e": True}, "revision": 2**53 + 1},
        {"outcome": "stale", "state": {f"k{i}": i for i in range(17)}, "revision": 8},
        {"outcome": "invalid", "detail": "x", "extra": float("inf")},
    ],
    ids=[
        "list-outcome",
        "dict-outcome",
        "null-outcome",
        "applied-revision-unmoved",
        "applied-negative-revision",
        "applied-nan-state",
        "stale-huge-revision",
        "stale-many-state-keys",
        "nonfinite-anywhere",
    ],
)
def test_result_rejects(data):
    assert describe_result(data, PROPOSAL) == VIEW_UNAVAILABLE


@pytest.mark.parametrize(
    "data, prefix, expected",
    [
        (
            {"outcome": "applied", "state": {"errors_only": True}, "revision": 8},
            "applied:",
            "revision 8",
        ),
        (
            {"outcome": "stale", "state": {"errors_only": True}, "revision": 7},
            "stale:",
            "revision 7",
        ),
        (
            {"outcome": "invalid", "detail": "d" * 300, "state": {}, "revision": 7},
            "invalid:",
            "d" * 200,
        ),
        ({"outcome": "unchanged", "state": {}, "revision": 7}, "unchanged:", ""),
        ({"outcome": "cancelled", "state": {}, "revision": 7}, "cancelled:", ""),
    ],
    ids=[
        "applied",
        "stale-same-revision",
        "invalid-detail-cut",
        "unchanged",
        "cancelled",
    ],
)
def test_result_accepts(data, prefix, expected):
    out = describe_result(data, PROPOSAL)
    assert out.startswith(prefix) and expected in out
    assert "d" * 201 not in out
