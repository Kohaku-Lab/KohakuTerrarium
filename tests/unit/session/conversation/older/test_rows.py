"""Rows for a file without them say what the model had at every turn of every branch."""

import pytest

from kohakuterrarium.session.resume.resume import SavedConversation
from kohakuterrarium.session.conversation.older.rows import (
    line_before_rows,
    lines_from_log,
    newest_through,
)
from tests.helpers.sessions.older_conversations import save_checkpoint
from tests.helpers.sessions.saved_lines import conversation_on

FIRST = [(1, 1), (2, 1), (3, 1), (4, 1)]
SECOND = [(1, 1), (2, 1), (3, 2), (4, 2)]


@pytest.fixture
def written(store):
    """Four turns, a summary of the first two, a fifth; and a second version from turn 3.

    By turn, the id of the last event."""
    ends = {}

    def turn(path):
        number, branch = path[-1]
        place = {"turn_index": number, "branch_id": branch}
        place["parent_branch_path"] = path[:-1]
        text = f"{number}.{branch}"
        for kind in ("user_message", "text_chunk"):
            _, ends[path[-1]] = store.append_event(
                "a", kind, {"content": f"{kind[0]}{text}"}, **place
            )

    for count in range(1, 5):
        turn(FIRST[:count])
    _, ends["summary"] = store.append_event(
        "a",
        "compact_complete",
        {
            "round": 1,
            "summary": "the first two",
            "replaced_from_event_id": 1,
            "replaced_to_event_id": ends[2, 1],
            "compact_path": [list(pair) for pair in FIRST],
            "compact_source_path": [[1, 1], [2, 1]],
        },
        turn_index=4,
        branch_id=1,
        parent_branch_path=FIRST[:-1],
    )
    turn([*FIRST, (5, 1)])
    turn(SECOND[:3])
    turn(SECOND)
    return ends


def _said(messages):
    return [
        "sum" if "the first two" in m["content"] else m["content"] for m in messages
    ]


def _turns(*pairs):
    return [f"{who}{turn}.{branch}" for turn, branch in pairs for who in "ut"]


def test_each_branch_has_what_was_said_on_it(store, written):
    line_before_rows(store, "a", store.get_events("a"))
    whole = conversation_on(store, "a", dict(SECOND))
    assert _said(whole["messages"]) == _turns(*SECOND)
    first = conversation_on(store, "a", dict([*FIRST, (5, 1)]))
    assert _said(first["messages"]) == ["sum", *_turns((3, 1), (4, 1), (5, 1))]
    assert first["compact_state"]["compact_count"] == 1


@pytest.mark.parametrize(
    ("until", "view", "said"),
    [
        ((2, 1), FIRST[:2], _turns(*FIRST[:2])),
        # The summary was not there yet.
        ((4, 1), FIRST, _turns(*FIRST)),
        ("summary", FIRST, ["sum", *_turns((3, 1), (4, 1))]),
        ((3, 2), SECOND[:3], _turns(*SECOND[:3])),
    ],
)
def test_a_cut_finds_what_was_there_then(store, written, until, view, said):
    line_before_rows(store, "a", store.get_events("a"))
    found = newest_through(store, "a", written[until], dict(view))
    assert _said(found["messages"]) == said


def test_an_older_file_is_converted_once_and_a_reader_writes_nothing(store, written):
    numbers = [n for n, _ in lines_from_log(store, "a").heads("a")]
    assert numbers and not store.lines.last("a")
    opened = SavedConversation(store, "a").line["messages"]
    count = store.lines.last("a")
    # The first two turns are shared: one row for the end of each.
    assert 0 < count <= len(numbers)
    assert SavedConversation(store, "a").line["messages"] == opened
    assert store.lines.last("a") == count


def test_what_was_saved_wins_over_what_the_log_would_say(store):
    store.append_event("a", "user_message", {"content": "q"}, turn_index=1, branch_id=1)
    place = {"turn_index": 1, "branch_id": 1}
    kept = [{"role": "user", "content": "as it was sent", "metadata": place}]
    save_checkpoint(store, "a", kept, branch=place, watermark=1)
    line = SavedConversation(store, "a").line
    assert [m["content"] for m in line["messages"]] == ["as it was sent"]
    store.append_event("a", "text_chunk", {"content": "more"}, **place)
    line = SavedConversation(store, "a").line
    assert [m["content"] for m in line["messages"]] == ["as it was sent", "more"]
