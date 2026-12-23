"""A page with shared branch paths says the same as the page with full ones."""

import json
import random

import pytest

import kohakuterrarium.session.history.paging as paging
from kohakuterrarium.session.history.page_paths import common_length, share_paths
from kohakuterrarium.session.history.records import history_page
from kohakuterrarium.session.store import SessionStore
from tests.helpers.shared_paths import with_paths


@pytest.fixture
def store(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    yield store
    store.close(update_status=False)


def write_turns(store, turns, rng=None):
    """Turns with three events each, some of them asked again on another branch."""
    path = []
    for turn in range(1, turns + 1):
        branches = rng.choice([1, 1, 2, 3]) if rng else 1
        for branch in range(1, branches + 1):
            for text in ("asked", "said", "ended"):
                store.append_event(
                    "ag",
                    "text",
                    {"content": f"{turn}.{branch} {text}"},
                    turn_index=turn,
                    branch_id=branch,
                    parent_branch_path=list(path),
                )
        if rng and rng.random() < 0.1:
            store.append_event("ag", "note", {"content": "outside any turn"})
        path.append((turn, rng.randint(1, branches) if rng else 1))


@pytest.mark.parametrize("seed", range(5))
def test_every_page_and_cursor_equals_the_page_with_full_paths(store, seed):
    write_turns(store, 40, random.Random(seed))
    args = {"session_id": "g", "limit": 17}
    pages = 0
    while True:
        full = history_page(store, "ag", **args)
        shared = json.loads(
            json.dumps(history_page(store, "ag", shared_paths=True, **args))
        )
        assert with_paths(shared) == json.loads(json.dumps(full))
        assert not any(event.get("parent_branch_path") for event in shared["events"])
        pages += 1
        if not full["history_page"]["has_older"]:
            break
        args |= {
            "before": full["history_page"]["before"],
            "history_id": full["history_page"]["history_id"],
        }
    assert pages > 3


def test_long_paths_do_not_fill_a_page_that_shares_them(store, monkeypatch):
    write_turns(store, 200)
    monkeypatch.setattr(paging, "MAX_PAGE_BYTES", 60_000)
    full = history_page(store, "ag", session_id="g", limit=90)
    shared = history_page(store, "ag", session_id="g", limit=90, shared_paths=True)
    assert len(full["events"]) < 50
    assert len(shared["events"]) == 90
    assert len(json.dumps(shared, separators=(",", ":")).encode()) <= 60_000


def test_a_shortened_record_keeps_its_whole_path(store, monkeypatch):
    path = [(turn, 1) for turn in range(1, 30)]
    for content in ("short", "x" * 50_000):
        store.append_event(
            "ag",
            "text",
            {"content": content},
            turn_index=30,
            branch_id=1,
            parent_branch_path=path,
        )
    monkeypatch.setattr(paging, "MAX_PAGE_BYTES", 20_000)
    page = with_paths(history_page(store, "ag", session_id="g", shared_paths=True))
    assert page["events"][1]["_history_truncated"]
    assert [event["parent_branch_path"] for event in page["events"]] == [
        [list(pair) for pair in path]
    ] * 2


def test_a_path_larger_than_a_page_is_shortened_as_on_a_full_page(store, monkeypatch):
    store.append_event(
        "ag",
        "text",
        {"content": "late"},
        turn_index=3000,
        branch_id=1,
        parent_branch_path=[(turn, 1) for turn in range(1, 3000)],
    )
    monkeypatch.setattr(paging, "MAX_PAGE_BYTES", 20_000)
    full = history_page(store, "ag", session_id="g")
    assert full["events"][0]["content"] == "late"
    assert with_paths(history_page(store, "ag", session_id="g", shared_paths=True)) == (
        full
    )


@pytest.mark.parametrize("path", [None, [], [[1, 1, 1]], [["1", 1]], "broken", [[1]]])
def test_a_path_that_is_not_plain_pairs_stays_on_its_record(path):
    record = {"type": "text", "parent_branch_path": path}
    good = {"type": "text", "parent_branch_path": [[1, 1]]}
    assert share_paths([good, record, good]) == (
        [
            {"type": "text", "parent_branch_path_ref": 0},
            record,
            {"type": "text", "parent_branch_path_ref": 0},
        ],
        [[0, [[1, 1]]]],
    )


def test_encoding_with_a_kept_path_equals_encoding_the_record():
    texts = paging._PathTexts()
    path = [[1, 1], [2, 3]]
    nested = {"parent_branch_path": path, "é": 'a "quote"'}
    for record in (
        {"type": "text", "parent_branch_path": path, "zz": 1, "a": nested},
        {"type": "text", "parent_branch_path": [[1, 1], [2, 3]]},
        {"type": "text", "parent_branch_path": [[1, 1]]},
        {"type": "text"},
    ):
        assert texts.encode(record)[0] == paging._canonical_json(record)


@pytest.mark.parametrize(
    "one, other, common",
    [
        ([], [[1, 1]], 0),
        ([[1, 1]], [[1, 1], [2, 1]], 1),
        ([[1, 1], [2, 1], [3, 1]], [[1, 1], [2, 2], [3, 1]], 1),
    ],
)
def test_common_length(one, other, common):
    assert common_length(one, other) == common_length(other, one) == common
