"""Pages of a history: every record once, bounded in bytes, whole turns."""

import base64
import json
import sqlite3
from contextlib import closing

import pytest

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.llm.media.artifacts import resolve_artifact_url
from kohakuterrarium.session.history import paging
from kohakuterrarium.session.history.paging import (
    HistoryPagingError,
    PageCursor,
    decode_cursor,
    encode_cursor,
    page_channels,
    require_bounded_history_page,
)
from kohakuterrarium.session.history.records import history_page
from kohakuterrarium.session.store import SessionStore


def say(store, *contents, **where):
    for content in contents:
        store.append_event("ag", "text", {"content": content}, **where)


def page(store, target="ag", **asked):
    return history_page(store, target, **asked)


def items(found):
    return found.get("items") or found.get("events") or found.get("messages") or []


def shown(found):
    return [item["content"] for item in items(found)]


def keys(found):
    return [item["_history_key"] for item in items(found)]


def before(found):
    return found["history_page"]["before"]


def after(found):
    return found["history_page"]["after"]


# ── Walking through a stream ──────────────────────────────────────

FIVE = ["c0", "c1", "c2", "c3", "c4"]


def events_of(store):
    # Imported ids do not follow the order in the file.
    for event_id, content in zip((100, 1, 50, 7, 3), FIVE):
        store.append_event("ag", "text", {"content": content, "event_id": event_id})
    store.append_event("ag:evil", "text", {"content": "another creature"})
    store.save_conversation("ag", [{"role": "user", "content": "snapshot"}])
    return lambda **asked: page(store, **asked)


def messages_of():
    """Channel messages whose ids are repeated or missing."""
    ids = [{"message_id": "dup"}, {"message_id": "dup"}, {}, {}, {"message_id": "m"}]
    return [{**one, "content": content} for one, content in zip(ids, FIVE)]


def channel_of(store):
    """A channel that was renamed twice, the first name used again since."""
    renames = []

    def rename(old, new, upto):
        renames.append({"old": old, "new": new, "upto": upto, "ts": 1})
        store.meta["channel_renames"] = list(renames)

    said = messages_of()
    store.save_channel_message("old", said[0])
    store.save_channel_message("old", said[1])
    rename("old", "middle", 2)
    store.save_channel_message("middle", said[2])
    rename("middle", "room", 1)
    for message in said[3:]:
        store.save_channel_message("room", message)
    store.save_channel_message("old", {"content": "a later channel"})
    return lambda **asked: page(store, "ch:room", **asked)


def merged_channel_of(store):
    messages = messages_of()
    return lambda **asked: page_channels(
        messages, session_id="g", channel="room", **asked
    )


def snapshot_of(store):
    store.save_conversation("ag", [{"role": "user", "content": c} for c in FIVE])
    return lambda **asked: page(store, stream="snapshot", **asked)


@pytest.mark.parametrize(
    "stream", [events_of, channel_of, merged_channel_of, snapshot_of]
)
def test_walking_back_and_forth_shows_each_record_once(store, stream):
    read = stream(store)
    found = read(limit=2)
    back = [found]
    while found["history_page"]["has_older"]:
        found = read(limit=2, before=before(found))
        back.append(found)
    assert [shown(one) for one in back] == [["c3", "c4"], ["c1", "c2"], ["c0"]]
    assert [one["history_page"]["has_newer"] for one in back] == [False, True, True]
    assert len({key for one in back for key in keys(one)}) == 5

    forth = [read(limit=2, after=after(found))]
    forth.append(read(limit=2, after=after(forth[0])))
    assert [items(one) for one in forth] == [items(back[1]), items(back[0])]
    end = read(limit=2, after=after(forth[1]))
    assert items(end) == [] and not end["history_page"]["reset_required"]


@pytest.mark.parametrize("stored", [True, False])
def test_a_page_around_a_message_goes_on_to_both_sides(store, stored):
    rows = [{"message_id": f"m{i}", "content": i} for i in range(40)]
    for one in rows:
        store.save_channel_message("room", one)

    def read(**asked):
        if stored:
            return page(store, "ch:room", **asked)
        return page_channels(rows, session_id="g", channel="room", **asked)

    found = read(around="m25", limit=14)
    assert shown(found) == list(range(15, 29))
    assert found["history_page"]["has_older"] and found["history_page"]["has_newer"]
    assert shown(read(before=before(found), limit=3)) == [12, 13, 14]
    assert shown(read(after=after(found), limit=3)) == [29, 30, 31]
    first = read(around="m2", limit=5)
    assert shown(first) == [0, 1, 2, 3, 4]
    assert not first["history_page"]["has_older"]
    with pytest.raises(NotFoundError):
        read(around="gone")


# ── Asking for a page ─────────────────────────────────────────────


@pytest.mark.parametrize(
    "asked",
    [
        {"limit": 0},
        {"limit": -1},
        {"limit": True},
        {"before": "not-a-valid-cursor!!"},
        {"before": ""},
        {"before": encode_cursor(PageCursor("events", "other", "ag:e000001", "f"))},
        {"before": encode_cursor(PageCursor("channel", "ag", "ag:e000001", "f"))},
        {
            "before": encode_cursor(PageCursor("events", "ag", "ag:e000001", "f")),
            "after": encode_cursor(PageCursor("events", "ag", "ag:e000000", "f")),
        },
        {"stream": "channel"},
    ],
)
def test_a_page_that_cannot_be_meant_is_refused(store, asked):
    say(store, "c0", "c1")
    with pytest.raises(HistoryPagingError):
        page(store, **asked)


def test_a_whole_history_is_never_sent_at_once(store):
    for asked in ({"paged": False, "limit": 400}, {"paged": True, "limit": 0}):
        with pytest.raises(HistoryPagingError):
            require_bounded_history_page(**asked)
    require_bounded_history_page(paged=True, limit=400)
    say(store, *map(str, range(paging.MAX_LIMIT + 5)))
    assert len(items(page(store, limit=10_000))) == paging.MAX_LIMIT


def test_a_history_goes_on_while_it_grows_and_starts_anew_when_it_is_another(store):
    say(store, "c0")
    history = page(store)["history_page"]["history_id"]
    say(store, "c1")
    grown = page(store, history_id=history)
    assert shown(grown) == ["c0", "c1"]
    assert not grown["history_page"]["reset_required"]
    stale = page(store, history_id="stale")
    assert stale["history_page"]["reset_required"] and items(stale) == []


@pytest.mark.parametrize("change", ["written-over", "deleted"])
def test_a_page_beside_a_record_that_changed_starts_anew(store, change):
    say(store, "c0", "c1", "c2")
    cursor = before(page(store, limit=2))
    ref = decode_cursor(cursor).ref
    if change == "deleted":
        del store.events[ref]
    else:
        store.events[ref] = {"content": "changed", "type": "text"}
    found = page(store, limit=2, before=cursor)
    assert found["history_page"]["reset_required"] and items(found) == []


def test_a_snapshot_changed_in_its_middle_starts_anew(store):
    store.save_conversation("ag", [{"content": text} for text in "ABCD"])
    newest = page(store, limit=1)
    assert newest["history_page"]["stream"] == "snapshot"
    store.save_conversation("ag", [{"content": text} for text in "AXYD"])
    found = page(store, stream="snapshot", limit=2, before=before(newest))
    assert found["history_page"]["reset_required"] and items(found) == []


@pytest.mark.parametrize("key", ["slips", "model_notes"])
def test_a_snapshot_does_not_show_what_only_the_model_read(store, key):
    metadata = {key: [[0, "for the model"]], "turn_index": 1}
    saved = {"role": "user", "content": "typed", "metadata": metadata}
    store.save_conversation("ag", [saved])
    (message,) = items(page(store))
    assert (message["content"], message["metadata"]) == ("typed", {"turn_index": 1})
    kept = store.load_conversation("ag")[0]["metadata"]
    assert kept == {"slips": [[0, "for the model"]], "turn_index": 1}


# ── What does not fit, and what cannot be read ────────────────────

DEEP = {
    "args": {
        "filters": [{"k": "v" * 60_000}],
        "nested": {"deep": {"deeper": ["x" * 60_000, {"y": "z" * 60_000}]}},
    },
    "content": [{"type": "image", "data": "b64" * 20_000}],
}


@pytest.mark.parametrize(
    ("rows", "budget", "whole"),
    [
        ([{"output": "x" * 3000, "name": "bash"}] * 3, 3100, False),
        ([{"output": "y" * 200_000}] * 50, 2048, False),
        ([{**DEEP, "name": "bash"}], 30_000, False),
        ([{"output": "x" * 5000, "name": "n" * 5000}], 2400, False),
        ([{"content": "z" * 4000}] * 40, 20_000, True),
        ([{"n": n} for n in range(600)], 20_000, True),
    ],
    ids=["long", "very-long", "nested", "long-name", "many", "many-small"],
)
def test_a_page_fills_its_bytes_and_never_exceeds_them(
    store, monkeypatch, rows, budget, whole
):
    for fields in rows:
        store.append_event("ag", "tool_result", dict(fields))
    monkeypatch.setattr(paging, "MAX_PAGE_BYTES", budget)
    found = page(store, limit=400)
    assert items(found)
    size = len(json.dumps(found, separators=(",", ":")).encode())
    assert size <= budget
    if whole:
        assert found["history_page"]["has_older"]
        assert size + size / len(items(found)) + 1500 > budget
    for item in items(found):
        assert item["type"] == "tool_result"
        assert ("_history_truncated" in item) is not whole
        assert (
            whole or decode_cursor(item["_history_detail"]).ref in item["_history_key"]
        )
    if rows[0].get("name") == "bash":
        assert {item["name"] for item in items(found)} == {"bash"}


def test_a_record_that_cannot_be_read_is_shown_as_such_and_passed(tmp_path):
    path = tmp_path / "damaged.kohakutr"
    store = SessionStore(path)
    say(store, "c0", "c1", "c2")
    store.close()
    with closing(sqlite3.connect(path)) as db, db:
        cut = "UPDATE events SET value=x'894B0101' WHERE CAST(key AS TEXT)=?"
        assert db.execute(cut, ("ag:e000001",)).rowcount == 1
    store = SessionStore(path)
    try:
        found = page(store, limit=2)
        lost, read = items(found)
        assert lost["_history_unavailable"] and read["content"] == "c2"
        assert decode_cursor(lost["_history_detail"]).ref == "ag:e000001"
        assert shown(page(store, limit=2, before=before(found))) == ["c0"]
    finally:
        store.close()


def test_a_page_reads_its_own_records_of_a_long_log(store):
    say(store, *map(str, range(300)))
    table, read, scans = store.events, [], []

    class Counting:
        def __getattr__(self, name):
            return getattr(table, name)

        def __getitem__(self, key):
            read.append(key)
            return table[key]

        def get_many(self, wanted, *default):
            read.extend(wanted)
            return table.get_many(wanted, *default)

        def keys(self, *args, **options):
            scans.append(args)
            return table.keys(*args, **options)

    cursor = before(page(store, limit=3))
    store.events = Counting()
    try:
        assert shown(page(store, limit=3, before=cursor)) == ["294", "295", "296"]
    finally:
        store.events = table
    assert 3 <= len(read) < 60 and not scans


# ── Whole turns ───────────────────────────────────────────────────


def turns(store, sizes):
    for turn, size in enumerate(sizes, start=1):
        for n in range(size):
            say(store, f"{turn}.{n}", turn_index=turn, branch_id=1)


def test_a_page_ends_where_a_turn_does_in_the_direction_it_is_read(store):
    turns(store, [3, 5, 2])
    newest = page(store, limit=4)
    assert shown(newest) == ["2.0", "2.1", "2.2", "2.3", "2.4", "3.0", "3.1"]
    older = page(store, limit=4, before=before(newest))
    assert shown(older) == ["1.0", "1.1", "1.2"]
    assert not older["history_page"]["has_older"]
    assert shown(page(store, limit=1, after=after(older))) == ["2.0", "2.1"]
    assert items(page(store, limit=4, after=after(older)))[:5] == items(newest)[:5]


def test_a_very_long_turn_is_cut_at_twice_the_limit(store):
    turns(store, [20])
    contents, asked = [], {}
    while len(contents) < 20:
        found = page(store, limit=4, **asked)
        assert len(items(found)) == min(8, 20 - len(contents))
        contents = shown(found) + contents
        asked = {"before": before(found)}
    assert contents == [f"1.{n}" for n in range(20)]


def test_branches_and_records_outside_a_turn_do_not_hold_a_page_open(store):
    say(store, "loose 0", "loose 1", "loose 2", "loose 3")
    say(store, "a", turn_index=1, branch_id=1)
    say(store, "b", "c", turn_index=1, branch_id=2)
    found = page(store, limit=1)
    assert shown(found) == ["b", "c"]
    assert shown(page(store, limit=2, before=before(found))) == ["loose 3", "a"]


# ── Diagnostics between the records ───────────────────────────────


def hooks(store, count):
    for _ in range(count):
        store.append_event("ag", "plugin_hook_timing", {"duration_ms": 1.5})


@pytest.mark.parametrize("limit", [1, 2, 400])
def test_times_of_plugins_are_passed_over_in_both_directions(store, limit):
    hooks(store, 3)
    found = page(store)
    assert items(found) == [] and not found["history_page"]["has_older"]
    say(store, "c0")
    oldest = page(store)
    hooks(store, 2)
    assert items(page(store, after=after(oldest))) == []
    say(store, "c1", "c2")
    hooks(store, 4)

    contents, asked = [], {}
    while len(contents) < 3:
        found = page(store, limit=limit, **asked)
        assert found["history_page"]["has_newer"] is bool(asked)
        contents = shown(found) + contents
        assert found["history_page"]["has_older"] is (len(contents) < 3)
        asked = {"before": before(found)}
    assert contents == ["c0", "c1", "c2"]

    found = page(store, limit=limit, after=after(oldest))
    assert shown(found) == ["c1", "c2"][:limit]
    assert found["history_page"]["has_newer"] is (limit == 1)


def test_photos_too_large_for_a_page_stay_in_their_channel_message(store, monkeypatch):
    monkeypatch.setattr(paging, "MAX_PAGE_BYTES", 6000)
    photos = [
        f"data:image/jpeg;base64,{base64.b64encode(bytes([n]) * 6000).decode()}"
        for n in (1, 2)
    ]
    content = [
        {"type": "text", "text": "Our lunch"},
        *({"type": "image_url", "image_url": {"url": photo}} for photo in photos),
    ]
    store.save_channel_message("room", {"content": content, "message_id": "m1"})
    written = []
    store.subscribe_artifacts(written.append)
    for _ in range(2):
        [message] = items(page(store, "ch:room"))
        text, *shown_photos = message["content"]
        assert text["text"] == "Our lunch" and "_history_truncated" not in message
        for part, photo in zip(shown_photos, photos, strict=True):
            address = part["image_url"]["url"]
            found = resolve_artifact_url(address, session_path=store.path)
            assert found.partition(",")[2] == photo.partition(",")[2]
    assert len(written) == 2
    # Reading changes nothing of what was recorded.
    assert store.get_channel_messages("room")[0]["content"] == content
