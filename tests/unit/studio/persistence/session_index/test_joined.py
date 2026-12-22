"""Unit tests for ``session_index.joined``: one list over several folders."""

import pytest

from kohakuterrarium.studio.persistence.session_index.entry import SessionIndexEntry
from kohakuterrarium.studio.persistence.session_index.joined import JoinedIndex
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex


def _entry(name, day, preview="", status="paused", pwd="", owners=()):
    return SessionIndexEntry(
        filename=f"{name}.kohakutr",
        name=name,
        file_mtime=1.0,
        file_size=1,
        preview=preview,
        config_path="",
        agents=[],
        pwd=pwd,
        config_type="agent",
        status=status,
        last_active=f"2026-01-{day:02d}T00:00:00",
        created_at="2026-01-01T00:00:00",
        format_version=2,
        node_id="",
        owners=list(owners),
    )


@pytest.fixture
def indexes(tmp_path):
    own, shared = SessionIndex(tmp_path / "own.kv"), SessionIndex(tmp_path / "all.kv")
    own.upsert_many(
        [
            _entry("same", 1, "kiwi", pwd="/a"),
            _entry("mine", 4, "plain", pwd="/a"),
        ]
    )
    shared.upsert_many(
        [
            _entry("same", 9, "secret mango", status="running", pwd="/a"),
            _entry("s2", 2, "kiwi kiwi kiwi", pwd="/b", owners=["7", "8"]),
            _entry("s3", 3, "a kiwi among many other words of a long text"),
            _entry("s5", 5, "plain", status="running"),
        ]
    )
    yield (own, None), (shared, None)
    own.close()
    shared.close()


def _names(page):
    return [row["name"] for row in page.rows]


def test_pages_are_cut_from_one_sorted_list(indexes):
    joined = JoinedIndex(*indexes)
    everything = ["s5", "mine", "s3", "s2", "same"]
    assert _names(joined.list()) == everything
    assert _names(joined.list(order="asc")) == everything[::-1]
    assert _names(joined.list(sort="name", order="asc")) == sorted(everything)
    pages = [joined.list(limit=2, offset=at) for at in (0, 2, 4, 6)]
    assert [_names(page) for page in pages] == [
        everything[:2],
        everything[2:4],
        everything[4:],
        [],
    ]
    assert {page.total for page in pages} == {5}


def test_a_name_means_the_first_folder_even_when_its_row_does_not_match(indexes):
    joined = JoinedIndex(*indexes)
    assert joined.list(search="mango").total == 0
    assert _names(joined.list(status="running")) == ["s5"]
    [row] = [row for row in joined.list().rows if row["name"] == "same"]
    assert row["preview"] == "kiwi"


def test_search_ranks_hits_of_all_folders_together(indexes):
    (own, _), (shared, _) = indexes
    joined = JoinedIndex(*indexes)
    page = joined.list(search="kiwi", sort="relevance")
    scores = {
        row["name"]: row["_fts_score"]
        for index in (shared, own)
        for row in index.matching(search="kiwi")
    }
    assert (
        _names(page) == sorted(scores, key=scores.get, reverse=True) and page.total == 3
    )
    assert "_fts_score" not in page.rows[0]
    least_first = joined.list(search="kiwi", sort="relevance", order="asc")
    assert _names(least_first) == _names(page)[::-1]


def test_locations_are_counted_over_all_folders(indexes):
    joined = JoinedIndex(*indexes)
    counts = joined.location_counts()
    assert counts[("", "/a")] == (2, "2026-01-04T00:00:00")
    assert counts[("", "/b")] == (1, "2026-01-02T00:00:00")
    assert _names(joined.list(locations={("", "/b")})) == ["s2"]


def test_a_part_with_an_owner_shows_only_what_that_owner_started(indexes):
    own, (shared, _) = indexes
    for owner in ("7", "8"):
        joined = JoinedIndex(own, (shared, owner))
        assert _names(joined.list()) == ["mine", "s2", "same"]
        assert joined.list(search="kiwi").total == 2
        assert set(joined.location_counts()) == {("", "/a"), ("", "/b")}
    assert _names(JoinedIndex(own, (shared, "")).list()) == ["mine", "same"]
    assert JoinedIndex((shared, "")).list().total == 0
