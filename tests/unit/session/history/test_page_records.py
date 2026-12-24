"""The whole record behind a shortened one of a page."""

from dataclasses import replace

import pytest

from kohakuterrarium.errors import ConflictError, NotFoundError
from kohakuterrarium.session.history import paging
from kohakuterrarium.session.history.paging import (
    HistoryPagingError,
    decode_cursor,
    encode_cursor,
)
from kohakuterrarium.session.history.records import history_detail, history_page


@pytest.mark.parametrize(
    "stream,target", [("events", "ag"), ("snapshot", "ag"), ("channel", "ch:room")]
)
def test_a_whole_record_is_the_one_that_was_shown_or_none(
    store, monkeypatch, stream, target
):
    monkeypatch.setattr(paging, "MAX_PAGE_BYTES", 2400)
    content = "漢字" * 10000
    if stream == "events":
        place = dict(turn_index=2, branch_id=1, parent_branch_path=[(1, 1)])
        store.append_event(target, "text", {"content": content}, **place)
    elif stream == "channel":
        store.save_channel_message("old-room", {"content": content})
        store.meta["channel_renames"] = [
            {"old": "old-room", "new": "room", "upto": 1, "ts": 1}
        ]
        store.save_channel_message("old-room", {"content": "later lifetime"})
    else:
        store.save_conversation(target, [{"role": "user", "content": content}])
    page = history_page(store, target, session_id="s", stream=stream)
    (item,) = page["events"] or page["messages"]
    asked = dict(
        session_id="s",
        stream=stream,
        ref=item["_history_detail"],
        history_id=page["history_page"]["history_id"],
    )
    record = history_detail(store, target, **asked)["record"]
    assert record["content"] == content
    assert record["_history_key"] == item["_history_key"]

    with pytest.raises(ConflictError):
        history_detail(store, target, **{**asked, "history_id": "foreign"})
    with pytest.raises(HistoryPagingError):
        history_detail(store, "ch:other" if stream == "channel" else "other", **asked)
    cursor = decode_cursor(asked["ref"])
    for ref in ("../secret", "other:e000000", "-1", "old-room:m000001"):
        forged = encode_cursor(replace(cursor, ref=ref))
        with pytest.raises(HistoryPagingError):
            history_detail(store, target, **{**asked, "ref": forged})

    if stream == "snapshot":
        store.save_conversation(target, [{"role": "user", "content": "changed"}])
    else:
        table = store.events if stream == "events" else store.channels
        table[cursor.ref] = {"content": "changed"}
        forged = encode_cursor(replace(cursor, fingerprint="u:fake"))
        with pytest.raises(ConflictError):
            history_detail(store, target, **{**asked, "ref": forged})
    with pytest.raises(ConflictError):
        history_detail(store, target, **asked)
    if stream == "snapshot":
        store.save_conversation(target, [])
    else:
        del table[cursor.ref]
    with pytest.raises(ConflictError if stream == "snapshot" else NotFoundError):
        history_detail(store, target, **asked)
