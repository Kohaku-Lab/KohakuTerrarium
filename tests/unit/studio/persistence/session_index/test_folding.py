"""Which session of the list a merged one is found as, for merges no journey makes."""

import pytest

from kohakuterrarium.studio.persistence.session_index import SessionIndex
from kohakuterrarium.studio.persistence.session_index.entry import SessionIndexEntry


def _entry(name: str, into: str, day: int) -> SessionIndexEntry:
    return SessionIndexEntry(
        filename=f"{name}.kohakutr",
        name=name,
        file_mtime=1.0,
        file_size=1,
        preview=f"words of {name}",
        config_path="",
        agents=[],
        pwd=f"/{name}",
        config_type="agent",
        status="completed" if into else "running",
        last_active=f"2026-01-{day:02d}T00:00:00",
        created_at="2026-01-01T00:00:00",
        format_version=3,
        node_id="",
        merged_into=into,
    )


@pytest.fixture
def index(tmp_path):
    index = SessionIndex(tmp_path / "index.kv")
    yield index
    index.close()


@pytest.mark.parametrize(
    ("into", "found_as"),
    [
        ({"a": "b", "b": "c", "c": ""}, {"a": "c", "b": "c", "c": "c"}),
        ({"a": "gone", "b": "a"}, {"a": "a", "b": "a"}),
        ({"a": "b", "b": "a"}, {"a": "a", "b": "b"}),
        ({"a": "a"}, {"a": "a"}),
    ],
    ids=["a chain", "its successor was deleted", "a loop", "itself"],
)
def test_a_merged_session_is_found_as_the_last_one_there(index, into, found_as):
    index.upsert_many(
        _entry(name, target, day) for day, (name, target) in enumerate(into.items(), 1)
    )
    listed = sorted(set(found_as.values()))
    page = index.list(limit=1, sort="name", order="asc")
    assert (page.rows[0]["name"], page.total) == (listed[0], len(listed))
    for name, home in found_as.items():
        rows = index.list(search=f'"words of {name}"').rows
        assert [row["name"] for row in rows] == [home]
        # The folder it was in still has it, under the one it went into.
        place = ("", f"/{name}")
        rows = index.list(locations={place}).rows
        assert [row["name"] for row in rows] == [home]
        assert index.location_counts()[place][0] == 1
        under = [row["name"] for row in index.merged_under(home)]
        assert (name in under) is (name != home)
    assert len(index.matching(every_file=True)) == len(into)
