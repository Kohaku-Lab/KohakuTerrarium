"""Branch paths stored as lineage nodes, against real session files."""

import sqlite3
from contextlib import closing

import pytest
from kohakuvault import KVault

from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.path_codec import (
    BranchPathCodec,
    node_id,
    writes_nodes,
)
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION

AGENT = "alice"


def _open(path, *, version=FORMAT_VERSION):
    store = SessionStore(path)
    if version is not None:
        store.meta["format_version"] = version
    return store


def _raw_rows(store):
    store.flush()
    return {key.decode(): row for key, row in store.events.raw.items()}


def _append(store, turn, branch, path, kind="text"):
    return store.append_event(
        AGENT,
        kind,
        {"content": f"{turn}.{branch}"},
        turn_index=turn,
        branch_id=branch,
        parent_branch_path=path,
    )


def test_a_path_is_stored_once_and_read_back_unchanged(tmp_path):
    path = tmp_path / "s.kohakutr"
    store = _open(path)
    try:
        lineage = [(1, 1), (2, 3)]
        for _ in range(3):
            _append(store, 3, 1, lineage)
        _append(store, 1, 1, [])
        store.append_event(AGENT, "text", {"content": "no lineage"})
        raw = _raw_rows(store)
        assert all("parent_branch_path" not in row for row in raw.values())
        nodes = [row.get("pbn") for row in raw.values()]
        leaf = node_id(node_id(0, 1, 1), 2, 3)
        assert nodes == [leaf, leaf, leaf, 0, None]
        assert len(store.event_paths) == 2

        events = store.get_events(AGENT)
        assert [event.get("parent_branch_path") for event in events] == [
            [[1, 1], [2, 3]],
            [[1, 1], [2, 3]],
            [[1, 1], [2, 3]],
            [],
            None,
        ]
        assert all("pbn" not in event for event in events)
    finally:
        store.close()

    for opened in (SessionStore(path), SessionStore(path, read_only=True)):
        try:
            assert opened.get_events(AGENT) == events
            assert opened.get_event_by_id(AGENT, events[0]["event_id"]) == events[0]
        finally:
            opened.close()
    view = SessionReadView(path)
    try:
        assert [row for _, row in view.items("events", prefix=f"{AGENT}:e")] == events
        assert view.get("events", f"{AGENT}:e000000") == events[0]
    finally:
        view.close()


def test_a_node_reaches_the_file_before_the_event_that_names_it(tmp_path):
    path = tmp_path / "s.kohakutr"
    store = _open(path)
    store._flush_every_n_events = 0
    store._flush._every_n = 0
    store._flush._every_seconds = 0
    try:
        _append(store, 2, 1, [(1, 1)])
        other = KVault(str(path), table="event_paths")
        other.enable_auto_pack()
        events = KVault(str(path), table="events")
        try:
            # The event is still buffered; its node is already committed.
            assert f"{AGENT}:e000000" not in events
            assert other.get(str(node_id(0, 1, 1))) == [0, 1, 1]
        finally:
            other.close()
            events.close()
    finally:
        store.close()


def test_one_read_shares_a_path_and_separate_reads_do_not(tmp_path):
    store = _open(tmp_path / "s.kohakutr")
    try:
        for _ in range(2):
            _append(store, 2, 1, [(1, 1)])
        store.flush()
        keys = [f"{AGENT}:e000000", f"{AGENT}:e000001"]
        first, second = store.events.get_many(keys)
        assert first["parent_branch_path"] is second["parent_branch_path"]
        first["parent_branch_path"].append([9, 9])
        again = store.events.get_many(keys)
        assert [row["parent_branch_path"] for row in again] == [[[1, 1]], [[1, 1]]]
    finally:
        store.close()


@pytest.mark.parametrize("version", [2, "2", 1])
def test_an_older_format_keeps_whole_paths(tmp_path, version):
    store = _open(tmp_path / "s.kohakutr", version=version)
    try:
        _append(store, 2, 1, [(1, 1)])
        assert list(_raw_rows(store).values())[0]["parent_branch_path"] == [[1, 1]]
        assert len(store.event_paths) == 0
    finally:
        store.close()


def test_a_file_without_a_marker_stores_nodes_once_it_has_one(tmp_path):
    store = _open(tmp_path / "s.kohakutr", version=None)
    try:
        _append(store, 2, 1, [(1, 1)])
        store.meta["format_version"] = FORMAT_VERSION
        _append(store, 2, 1, [(1, 1)])
        first, second = _raw_rows(store).values()
        assert first["parent_branch_path"] == [[1, 1]] and "pbn" not in first
        assert second["pbn"] == node_id(0, 1, 1)
        assert [e["parent_branch_path"] for e in store.get_events(AGENT)] == [
            [[1, 1]],
            [[1, 1]],
        ]
    finally:
        store.close()


def test_format_marker_decides_node_storage():
    assert writes_nodes({}) is None
    assert writes_nodes({"format_version": 2}) is False
    assert writes_nodes({"format_version": 3}) is True
    assert writes_nodes({"format_version": "4"}) is True
    assert writes_nodes({"format_version": True}) is False
    assert writes_nodes({"format_version": "x"}) is False


@pytest.mark.parametrize(
    "path", ["oops", [[1]], [[1, "2"]], [[True, 1]], [[1, 2, 3]], [1, 2]]
)
def test_a_value_that_is_not_a_branch_path_is_stored_as_given(tmp_path, path):
    store = _open(tmp_path / "s.kohakutr")
    try:
        store.events["x:e000000"] = {"parent_branch_path": path}
        assert _raw_rows(store)["x:e000000"] == {"parent_branch_path": path}
        assert store.events["x:e000000"] == {"parent_branch_path": path}
    finally:
        store.close()


def test_two_writers_recording_sibling_branches_keep_both(tmp_path):
    table = KVault(str(tmp_path / "paths.kvault"), table="event_paths")
    table.enable_auto_pack()
    try:
        writers = [BranchPathCodec(table, encodes=lambda: True) for _ in range(2)]
        base = {"parent_branch_path": [[1, 1]]}
        assert writers[0].encode(dict(base)) == writers[1].encode(dict(base))
        left = writers[0].encode({"parent_branch_path": [[1, 1], [2, 1]]})
        right = writers[1].encode({"parent_branch_path": [[1, 1], [2, 2]]})
        assert left["pbn"] != right["pbn"]
        reader = BranchPathCodec(table, encodes=lambda: False)
        decoded = reader.decode_many([dict(left), dict(right)])
        assert [row["parent_branch_path"] for row in decoded] == [
            [[1, 1], [2, 1]],
            [[1, 1], [2, 2]],
        ]
        # A reader stores nothing, whatever it is asked to write.
        assert reader.encode(dict(base)) == base
    finally:
        table.close()


def test_a_new_turn_writes_one_node_and_a_reopened_store_writes_none(tmp_path):
    path = tmp_path / "s.kohakutr"
    store = _open(path)
    writes = []
    original = store.event_paths.put_many

    def counted(rows):
        writes.append(len(rows))
        return original(rows)

    store.event_paths.put_many = counted
    try:
        lineage = []
        for turn in range(1, 6):
            _append(store, turn, 1, list(lineage))
            _append(store, turn, 1, list(lineage))
            lineage.append((turn, 1))
        # Turn 1 has an empty path; each later turn adds exactly one node.
        assert writes == [1, 1, 1, 1]
        # A branch off turn 3 shares its first two nodes.
        _append(store, 3, 2, lineage[:2])
        _append(store, 4, 1, [*lineage[:2], (3, 2)])
        assert writes == [1, 1, 1, 1, 1]
        expected = store.get_events(AGENT)
    finally:
        store.close()

    store = SessionStore(path)
    writes.clear()
    store.event_paths.put_many = counted
    try:
        _append(store, 5, 1, lineage[:4])
        assert writes == []
        assert store.get_events(AGENT)[:-1] == expected
    finally:
        store.close()


@pytest.mark.parametrize("damage", ["gone", "cut short", "another row"])
def test_events_under_a_damaged_node_keep_their_branch(tmp_path, damage):
    """One bad row of the lineage table must not take the events after it away."""
    path = tmp_path / "s.kohakutr"
    store = _open(path)
    lineage = [(1, 1), (2, 2), (3, 1)]
    for turn in range(1, 5):
        _append(store, turn, 1, lineage[: turn - 1])
    store.flush()
    expected = store.get_events(AGENT)
    store.close()
    key = str(node_id(node_id(0, 1, 1), 2, 2)).encode()
    with closing(sqlite3.connect(path)) as db, db:
        if damage == "gone":
            db.execute("DELETE FROM event_paths WHERE key = ?", (key,))
        elif damage == "cut short":
            cut = "substr(value, 1, length(value) - 2)"
            db.execute(f"UPDATE event_paths SET value = {cut} WHERE key = ?", (key,))
        else:
            other = str(node_id(0, 1, 1)).encode()
            db.execute(
                "UPDATE event_paths SET value = "
                "(SELECT value FROM event_paths WHERE key = ?) WHERE key = ?",
                (other, key),
            )
    store = SessionStore(path)
    try:
        assert store.get_events(AGENT) == expected
        _append(store, 5, 1, [*lineage, (4, 1)])
        store.flush()
    finally:
        store.close()
    with closing(sqlite3.connect(path)) as db:
        stored = db.execute(
            "SELECT count(*) FROM event_paths WHERE key = ?", (key,)
        ).fetchone()[0]
    assert stored == 1
    store = SessionStore(path)
    try:
        # The rewritten row is the right one again.
        assert store.event_paths[key.decode()] == [node_id(0, 1, 1), 2, 2]
        assert store.get_events(AGENT)[:-1] == expected
    finally:
        store.close()


def test_an_event_whose_node_stands_for_nothing_known_stays_readable(tmp_path):
    table = KVault(str(tmp_path / "paths.kvault"), table="event_paths")
    table.enable_auto_pack()
    try:
        table["5"] = [6, 1, 1]
        table["6"] = [5, 2, 1]
        table["7"] = [0, "1", 1]
        codec = BranchPathCodec(table, encodes=lambda: False)
        for node in (5, 7, -1, "5", True):
            assert codec.decode_many([{"content": "said", "pbn": node}]) == [
                {"content": "said"}
            ]
    finally:
        table.close()


def test_events_copied_between_stores_keep_their_paths(tmp_path):
    source = _open(tmp_path / "a.kohakutr")
    target = _open(tmp_path / "b.kohakutr")
    try:
        _append(source, 3, 2, [(1, 1), (2, 1)], kind="user_message")
        source.flush()
        rows = [(key, row) for key, row in source.events.items()]
        target.events.put_many(rows)
        target.flush()
        assert target.get_events(AGENT) == source.get_events(AGENT)
        assert len(target.event_paths) == 2
    finally:
        source.close()
        target.close()
