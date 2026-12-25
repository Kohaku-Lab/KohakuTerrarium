"""Unit tests for :mod:`kohakuterrarium.session.pearls.read`."""

import pytest

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.session.conversation.continuation import persist_branch_view
from kohakuterrarium.session.pearls.read import (
    find_pearl,
    find_version,
    list_pearls,
    session_pearls,
    version_content,
)
from kohakuterrarium.session.pearls.record import new_version


def _add(store, html, turn, branch, path=(), **extra):
    rel = f"apps/docs/{html}.html"
    store.write_artifact(rel, html.encode())
    version = new_version("w1", "page", "Plan", rel, media_type="text/html", **extra)
    store.append_event(
        "a",
        "pearl_version",
        version,
        turn_index=turn,
        branch_id=branch,
        parent_branch_path=list(path),
    )
    return version["version_id"]


def test_each_branch_lists_its_own_versions_and_any_can_be_read(store):
    first = _add(store, "one", 1, 1, data={"big": 1})
    left = _add(store, "left", 2, 1, [(1, 1)])
    right = _add(store, "right", 2, 2, [(1, 1)])

    def ids(view):
        (pearl,) = list_pearls(store, "a", view)
        return [v["version_id"] for v in pearl["versions"]]

    assert ids({1: 1, 2: 1}) == [first, left]
    assert ids({1: 1, 2: 2}) == ids(None) == [first, right]
    name, _, newest, content = find_pearl(store, "b", "w1")
    assert (name, newest["version_id"], content) == ("a", right, b"right")
    found = find_pearl(store, "a", "w1", None, {1: 1, 2: 1})
    assert found[2]["version_id"] == left
    assert find_pearl(store, "a", "w1", 1)[3] == b"one"
    assert find_pearl(store, "a", "w1", 3) is None is find_pearl(store, "a", "other")
    assert [(p["creature"], p["latest"]) for p in session_pearls(store, "b")] == [
        ("a", 2)
    ]
    (listed,) = list_pearls(store, "a")
    assert "data" not in listed["versions"][0] and "state" not in listed

    pearl, version = find_version(store, "a", "w1", left)
    assert version_content(store, version) == b"left" and pearl["kind"] == "page"
    for missing in (("w1", "v_no"), ("nope", left)):
        with pytest.raises(NotFoundError):
            find_version(store, "a", *missing)

    # The branch the user chose to look at counts where none is named.
    persist_branch_view(store, "a", {1: 1, 2: 1})
    assert ids(None) == [first, left]


def test_content_outside_the_session_is_refused(store, tmp_path):
    (tmp_path / "secret.txt").write_text("no")
    with pytest.raises(InvalidRequestError):
        version_content(store, {"artifact": "../secret.txt"})


def test_app_state_counts_on_every_branch(store):
    store.append_event(
        "a",
        "widget",
        {
            "widget_id": "w1",
            "renderer": "kt.app",
            "title": "Plan",
            "spec": {"sha256": "x", "document_url": "/api/sessions/s/artifacts/x"},
        },
        turn_index=1,
        branch_id=1,
        parent_branch_path=[],
    )
    _add(store, "right", 2, 2, [(1, 1)])
    version = _add(store, "left", 2, 1, [(1, 1)])
    store.append_event(
        "a",
        "widget_state",
        {"widget_id": "w1", "state": {"done": True}},
        turn_index=2,
        branch_id=2,
        parent_branch_path=[(1, 1)],
    )
    pearl, _ = find_version(store, "a", "w1", version)
    assert pearl["state"] == {"done": True}
    _, shown, newest, _ = find_pearl(store, "a", "w1", None, {1: 1, 2: 1})
    assert (newest["version_id"], shown["state"]) == (version, {"done": True})
