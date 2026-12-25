"""Branch paths stored as lineage nodes, against real session files."""

import sqlite3
from contextlib import closing

import pytest
from kohakuvault import KVault

from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.store.events.path_codec import BranchPathCodec, node_id
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION

AGENT = "alice"


@pytest.fixture
def store(open_store):
    store = open_store()
    store.meta["format_version"] = FORMAT_VERSION
    return store


@pytest.fixture
def paths(tmp_path):
    """The table of paths alone."""
    with closing(KVault(str(tmp_path / "paths.kvault"), table="event_paths")) as table:
        table.enable_auto_pack()
        yield table


def _raw_rows(store):
    store.flush()
    return {key.decode(): row for key, row in store.events.raw.items()}


def _paths(store):
    return [event.get("parent_branch_path") for event in store.get_events(AGENT)]


def _append(store, turn, branch, path, kind="text"):
    return store.append_event(
        AGENT,
        kind,
        {"content": f"{turn}.{branch}"},
        turn_index=turn,
        branch_id=branch,
        parent_branch_path=path,
    )


def test_a_path_is_stored_once_and_read_back_unchanged(store, open_store):
    lineage = [(1, 1), (2, 3)]
    for _ in range(3):
        _append(store, 3, 1, lineage)
    _append(store, 1, 1, [])
    store.append_event(AGENT, "text", {"content": "no lineage"})
    raw = _raw_rows(store)
    assert all("parent_branch_path" not in row for row in raw.values())
    leaf = node_id(node_id(0, 1, 1), 2, 3)
    assert [row.get("pbn") for row in raw.values()] == [leaf, leaf, leaf, 0, None]
    assert len(store.event_paths) == 2
    events = store.get_events(AGENT)
    assert _paths(store) == [*[[[1, 1], [2, 3]]] * 3, [], None]
    assert all("pbn" not in event for event in events)
    store.close()

    for opened in (open_store(), open_store(read_only=True)):
        assert opened.get_events(AGENT) == events
        assert opened.get_event_by_id(AGENT, events[0]["event_id"]) == events[0]
    with closing(SessionReadView(store.path)) as view:
        assert [row for _, row in view.items("events", prefix=f"{AGENT}:e")] == events
        assert view.get("events", f"{AGENT}:e000000") == events[0]


def test_a_node_reaches_the_file_before_the_event_that_names_it(store, open_store):
    store.close()
    store = open_store(flush_every_n_events=0, flush_every_n_seconds=0)
    _append(store, 2, 1, [(1, 1)])
    with (
        closing(KVault(store.path, table="event_paths")) as nodes,
        closing(KVault(store.path, table="events")) as events,
    ):
        nodes.enable_auto_pack()
        # The event is still buffered; its node is already committed.
        assert f"{AGENT}:e000000" not in events
        assert nodes.get(str(node_id(0, 1, 1))) == [0, 1, 1]


def test_one_read_shares_a_path_and_separate_reads_do_not(store):
    for _ in range(2):
        _append(store, 2, 1, [(1, 1)])
    store.flush()
    keys = [f"{AGENT}:e000000", f"{AGENT}:e000001"]
    first, second = store.events.get_many(keys)
    assert first["parent_branch_path"] is second["parent_branch_path"]
    first["parent_branch_path"].append([9, 9])
    again = store.events.get_many(keys)
    assert [row["parent_branch_path"] for row in again] == [[[1, 1]], [[1, 1]]]


@pytest.mark.parametrize(
    ("version", "nodes"),
    [(1, False), ("2", False), (True, False), ("x", False), (3, True), ("4", True)],
)
def test_the_format_says_whether_paths_are_nodes(store, version, nodes):
    store.meta["format_version"] = version
    _append(store, 2, 1, [(1, 1)])
    [row] = _raw_rows(store).values()
    assert ("pbn" in row, "parent_branch_path" in row) == (nodes, not nodes)
    assert len(store.event_paths) == nodes
    assert _paths(store) == [[[1, 1]]]


def test_a_file_without_a_marker_stores_nodes_once_it_has_one(open_store):
    store = open_store()
    _append(store, 2, 1, [(1, 1)])
    store.meta["format_version"] = FORMAT_VERSION
    _append(store, 2, 1, [(1, 1)])
    first, second = _raw_rows(store).values()
    assert first["parent_branch_path"] == [[1, 1]] and "pbn" not in first
    assert second["pbn"] == node_id(0, 1, 1)
    assert _paths(store) == [[[1, 1]], [[1, 1]]]


@pytest.mark.parametrize(
    "path", ["oops", [[1]], [[1, "2"]], [[True, 1]], [[1, 2, 3]], [1, 2]]
)
def test_a_value_that_is_not_a_branch_path_is_stored_as_given(store, path):
    store.events["x:e000000"] = {"parent_branch_path": path}
    assert _raw_rows(store)["x:e000000"] == {"parent_branch_path": path}
    assert store.events["x:e000000"] == {"parent_branch_path": path}


def test_two_writers_recording_sibling_branches_keep_both(paths):
    writers = [BranchPathCodec(paths, encodes=lambda: True) for _ in range(2)]
    base = {"parent_branch_path": [[1, 1]]}
    assert writers[0].encode(dict(base)) == writers[1].encode(dict(base))
    left = writers[0].encode({"parent_branch_path": [[1, 1], [2, 1]]})
    right = writers[1].encode({"parent_branch_path": [[1, 1], [2, 2]]})
    reader = BranchPathCodec(paths, encodes=lambda: False)
    decoded = reader.decode_many([dict(left), dict(right)])
    assert [row["parent_branch_path"] for row in decoded] == [
        [[1, 1], [2, 1]],
        [[1, 1], [2, 2]],
    ]
    # A reader stores nothing, whatever it is asked to write.
    assert reader.encode(dict(base)) == base


def test_a_new_turn_writes_one_node_and_a_reopened_store_writes_none(store, open_store):
    writes = []

    def count(store):
        put_many = store.event_paths.put_many

        def counted(rows):
            writes.append(len(rows))
            return put_many(rows)

        store.event_paths.put_many = counted

    count(store)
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
    store.close()

    store = open_store()
    writes.clear()
    count(store)
    _append(store, 5, 1, lineage[:4])
    assert writes == []
    assert store.get_events(AGENT)[:-1] == expected


def _cut_short(rows, key):
    rows.execute(
        "UPDATE event_paths SET value = substr(value, 1, length(value) - 2) "
        "WHERE key = ?",
        (key,),
    )


def _delete(rows, key):
    rows.execute("DELETE FROM event_paths WHERE key = ?", (key,))


def _take_the_value_of_another(rows, key):
    rows.execute(
        "UPDATE event_paths SET value = "
        "(SELECT value FROM event_paths WHERE key = ?) WHERE key = ?",
        (str(node_id(0, 1, 1)).encode(), key),
    )


@pytest.mark.parametrize("harm", [_delete, _cut_short, _take_the_value_of_another])
def test_events_under_a_damaged_node_keep_their_branch(store, open_store, harm):
    """One bad row of the lineage table must not take the events after it away."""
    lineage = [(1, 1), (2, 2), (3, 1)]
    for turn in range(1, 5):
        _append(store, turn, 1, lineage[: turn - 1])
    expected = store.get_events(AGENT)
    store.close()
    node = str(node_id(node_id(0, 1, 1), 2, 2))
    with closing(sqlite3.connect(store.path)) as db, db:
        harm(db, node.encode())
    store = open_store()
    assert store.get_events(AGENT) == expected
    _append(store, 5, 1, [*lineage, (4, 1)])
    store.close()
    store = open_store()
    # The rewritten row is the right one again.
    assert store.event_paths[node] == [node_id(0, 1, 1), 2, 2]
    assert store.get_events(AGENT)[:-1] == expected


@pytest.mark.parametrize("node", [5, 7, -1, "5", True])
def test_an_event_whose_node_stands_for_nothing_known_stays_readable(paths, node):
    paths["5"] = [6, 1, 1]
    paths["6"] = [5, 2, 1]
    paths["7"] = [0, "1", 1]
    codec = BranchPathCodec(paths, encodes=lambda: False)
    assert codec.decode_many([{"content": "said", "pbn": node}]) == [
        {"content": "said"}
    ]


def test_events_copied_between_stores_keep_their_paths(store, open_store):
    target = open_store("b.kohakutr")
    target.meta["format_version"] = FORMAT_VERSION
    _append(store, 3, 2, [(1, 1), (2, 1)], kind="user_message")
    store.flush()
    target.events.put_many(list(store.events.items()))
    assert target.get_events(AGENT) == store.get_events(AGENT)
    assert len(target.event_paths) == 2
