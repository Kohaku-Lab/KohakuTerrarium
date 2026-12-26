"""Conversations that an earlier KT stored in shared segments are read as they were."""

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.conversation.snapshot import (
    forget_whole,
    load_records,
    unreadable_rows,
)

SAID = [{"role": "user", "content": "h\u00e9", "metadata": {"turn_index": 1}}]
# The segment of ``SAID``, byte for byte as that KT wrote it.
NAME = "798f700b3f2cf3c67cd50f87a4d97bf3"
PACKED = b"\x91\x83\xa7content\xa3h\xc3\xa9\xa8metadata\x81\xaaturn_index\x01\xa4role\xa4user"
MORE = [{"role": "assistant", "content": "more"}]


def _row(at, path, *parts, count):
    state = {"compact_count": 0, "last_compact_time": 0.0}
    row = {"path": path, "at": at, "held": True, "parts": list(parts), "count": count}
    return {**row, "watermark": at, "compact_state": state}


@pytest.fixture
def saved(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    store.messages[f"c:{NAME}"] = PACKED
    store.messages["r:a:000000"] = _row(1, [[1, 1]], NAME, count=1)
    store.messages["r:a:000001"] = _row(2, [[1, 2]], NAME, MORE, count=2)
    store.messages["r:b:000000"] = _row(1, [[1, 1]], NAME, count=1)
    yield store
    store.close(update_status=False)


def test_a_conversation_is_put_together_from_its_parts(saved):
    records = load_records(saved, "a")
    assert [(one["path"], one["messages"]) for one in records] == [
        ([[1, 1]], SAID),
        ([[1, 2]], [*SAID, *MORE]),
    ]
    assert saved.load_conversation("a") == [*SAID, *MORE]
    assert saved.load_conversation("b") == SAID


def test_what_others_share_stays_when_one_is_forgotten(saved):
    forget_whole(saved.state, saved.conversation, "a")
    assert saved.load_conversation("a") is None
    assert saved.load_conversation("b") == SAID
    forget_whole(saved.state, saved.conversation, "b")
    assert not saved.messages[f"c:{NAME}"]


def test_a_damaged_segment_costs_only_who_is_made_of_it(saved):
    saved.messages[f"c:{NAME}"] = b"\xc1"
    saved.messages["r:b:000001"] = _row(2, [[1, 2]], MORE, count=1)
    assert saved.load_conversation("a") is None
    assert load_records(saved, "a") == []
    assert unreadable_rows(saved, "a") == [f"c:{NAME}"]
    assert saved.load_conversation("b") == MORE
