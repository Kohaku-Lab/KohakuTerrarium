"""Where the logs of two machines part, in the cases a journey does not reach."""

import time

import pytest

from kohakuterrarium.session.conversation.continuation import load_persisted_branch_view
from kohakuterrarium.session.history.replay import replay_conversation
from kohakuterrarium.session.machines.parts import PART_KEY
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.session.parting.bring import bring_into_file


def _say(store, *rows):
    """Append ``(type, data, turn, branch)`` rows of the creature ``a``."""
    for kind, data, turn, branch in rows:
        path = [(t, 1) for t in range(1, turn)] if turn else None
        store.append_event(
            "a",
            kind,
            dict(data),
            turn_index=turn,
            branch_id=branch,
            parent_branch_path=path,
        )


def _asks(text, turn):
    return ("user_message", {"content": text}, turn, 1)


def _answers(text, turn):
    return ("text_chunk", {"content": text}, turn, 1)


def _file(path, *rows):
    store = SessionStore(path)
    store.init_meta(path.stem, "agent", "", f"/on/{path.stem}", ["a"])
    _say(store, *rows)
    return store


@pytest.fixture(params=["one moment", "a clock that runs"])
def two_sides(tmp_path, request, monkeypatch):
    """Two files with the same beginning; how to go on in each, and to join them.

    In ``one moment`` both sides write everything with the same time.
    """
    if request.param == "one moment":
        monkeypatch.setattr(time, "time", lambda: 1_700_000_000.0)

    def make(shared, here, away):
        store = _file(tmp_path / "here.kohakutr", *shared)
        part = SessionStore(tmp_path / "away.kohakutr")
        part.init_meta("away", "agent", "", "/on/away", ["a"])
        for event in store.get_events("a"):
            part.append_event("a", event["type"], dict(event))
        part.meta[PART_KEY] = {"session_id": "here", "machine": "bay"}
        _say(store, *here)
        _say(part, *away)
        part.close()
        stores.append(store)
        return store, tmp_path / "away.kohakutr"

    stores = []
    yield make
    for store in stores:
        store.close()


def _texts(store, view):
    messages = replay_conversation(store.get_events("a"), branch_view=view)
    return [m["content"] for m in messages if "[system]" not in m["content"]]


def _line(store):
    [line] = [e for e in store.get_events("a") if e["type"] == "file_note"]
    return line


def _there(store):
    turn, branch = _line(store)["last"]
    [path] = {
        tuple(map(tuple, e["parent_branch_path"]))
        for e in store.get_events("a")
        if (e.get("turn_index"), e.get("branch_id")) == (turn, branch)
    }
    return dict(path) | {turn: branch}


def test_a_line_cut_in_an_answer_makes_two_versions_of_that_turn(two_sides):
    store, part = two_sides(
        [_asks("why", 1), _answers("Because ", 1)],
        [_asks("go on", 2), _answers("Sure.", 2)],
        [_answers("of rain.", 1), _asks("thanks", 2), _answers("Welcome.", 2)],
    )
    assert bring_into_file(store, part)
    view = load_persisted_branch_view(store, "a")
    assert _texts(store, view) == ["why", "Because ", "go on", "Sure."]
    assert _texts(store, _there(store)) == [
        "why",
        "Because of rain.",
        "thanks",
        "Welcome.",
    ]
    assert (_line(store)["turn"], _line(store)["messages"]) == (1, 3)


def _row(kind, turn=1, **data):
    return (kind, data, turn, 1 if turn else None)


@pytest.mark.parametrize(
    ("here", "goes_on"),
    [
        ([], True),
        ([_row("activity:session_info"), _row("processing_end")], True),
        ([_row("activity:model_switch", model="m")], True),
        ([_row("text_chunk", content="", finalize="recovered")], True),
        ([_row("widget_close", None, widget_id="q", reason="cancelled")], True),
        ([_row("workspace_moved", None, notice="[system] here", pwd="/here")], True),
        ([_answers("of the sun.", 1)], False),
        ([_answers("Going on.", 2)], False),
        ([_row("tool_call", name="read", call_id="c", args={})], False),
    ],
    ids=[
        "nothing",
        "the start",
        "a notice",
        "text the cut left",
        "a question the cut closed",
        "another folder",
        "it went on in the turn",
        "it went on in the next one",
        "it only began a tool",
    ],
)
def test_a_cut_answer_goes_on_unless_something_was_said_here(two_sides, here, goes_on):
    store, part = two_sides(
        [_asks("why", 1), _answers("Because ", 1)], here, [_answers("of rain.", 1)]
    )
    assert bring_into_file(store, part)
    texts = _texts(store, load_persisted_branch_view(store, "a"))
    assert ("Because of rain." in texts) == goes_on
    assert (_line(store)["here"], _line(store)["turn"]) == (None if goes_on else 1, 1)


@pytest.mark.parametrize("paths", [True, False], ids=["with paths", "without"])
@pytest.mark.parametrize("turn", [2, 3], ids=["as the line was cut", "later"])
def test_a_summary_of_the_away_side_covers_its_own_branch_only(two_sides, turn, paths):
    shared = [_asks("one", 1), _answers("1", 1), _asks("two", 2), _answers("2", 2)]
    summary = {"summary_text": "SHORT", "replaced_from_event_id": 1}
    summary["replaced_to_event_id"] = 2 * turn
    if paths:
        covered = [[t, 1] for t in range(1, turn + 1)]
        summary |= {"compact_path": covered, "compact_source_path": covered}
    away = [_asks("away", 3), _answers("4", 3)]
    at = 0 if turn == 2 else len(away)
    away.insert(at, ("compact_replace", summary, turn, 1))
    away += [_asks("more", 4), _answers("5", 4)]

    store, part = two_sides(shared, [_asks("here", 3), _answers("3", 3)], away)
    bring_into_file(store, part)
    view = load_persisted_branch_view(store, "a")
    assert _texts(store, view) == ["one", "1", "two", "2", "here", "3"]
    texts = _texts(store, _there(store))
    kept = ["away", "4"] if turn == 2 else []
    assert "SHORT" in texts[0] and texts[1:] == [*kept, "more", "5"]
    assert _line(store)["turn"] == 3


@pytest.mark.parametrize(
    "away",
    [
        [("processing_end", {}, 1, 1), ("token_usage", {"total_tokens": 5}, 1, 1)],
        [("plugin_hook_timing", {"ms": 1}, None, None)],
        [("compact_complete", {"summary": "s", "round": 1}, 1, 1)],
        [],
    ],
    ids=["the turn only ended there", "it only stopped", "it summed up", "nothing"],
)
def test_nothing_is_added_when_the_away_side_said_nothing(two_sides, away):
    store, part = two_sides(
        [_asks("one", 1), _answers("1", 1)], [_asks("here", 2)], away
    )
    before = store.get_events("a")
    assert not bring_into_file(store, part)
    assert store.get_events("a") == before


def test_the_time_alone_is_told_by_the_clock_of_the_host(two_sides):
    """The clock of the other machine may be wrong by minutes."""
    store, path = two_sides(
        [_asks("one", 1)], [_asks("here", 2)], [_asks("away", 2), _answers("a", 2)]
    )
    part = SessionStore(path)
    asked, answered = [e["ts"] for e in part.get_events("a") if e["turn_index"] == 2]
    part.meta[PART_KEY] = dict(part.meta[PART_KEY]) | {"clock_ahead": 420}
    part.close()
    assert bring_into_file(store, path)
    line = _line(store)
    assert (line["since"], line["until"]) == (asked - 420, answered - 420)


def test_a_part_that_comes_twice_is_added_once(two_sides):
    store, part = two_sides(
        [_asks("one", 1)], [_asks("here", 2)], [_asks("away", 2), _answers("a", 2)]
    )
    assert bring_into_file(store, part)
    assert not bring_into_file(store, part)
    assert _line(store)["messages"] == 2


def test_rows_that_both_sides_wrote_alike_after_they_parted_are_two(two_sides):
    ended = ("processing_end", {}, 2, 1)
    store, part = two_sides(
        [_asks("one", 1), _answers("1", 1)],
        [_asks("here", 2), ended],
        [_asks("away", 2), ended, _asks("more", 3)],
    )
    assert bring_into_file(store, part)
    assert _texts(store, _there(store)) == ["one", "1", "away", "more"]


def test_rows_of_no_turn_stay_with_the_turn_they_were_written_in(two_sides):
    note = ("file_note", {"kind": "not_saved", "error": "full"}, None, None)
    store, part = two_sides(
        [_asks("one", 1)], [_asks("here", 2)], [_asks("away", 2), note]
    )
    bring_into_file(store, part)
    [kept] = [e for e in store.get_events("a") if e.get("error") == "full"]
    assert (kept["turn_index"], kept["branch_id"]) == (2, 2)
