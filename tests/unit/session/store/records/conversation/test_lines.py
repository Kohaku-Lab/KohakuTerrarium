"""The rows a conversation is made of: how they stand in the file, and what a cut keeps."""

import sqlite3
from contextlib import closing

import pytest
from kohakuvault import DataPacker

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.core.conversation.sent_prompt import SENT_KEY
from kohakuterrarium.session.store.fork import perform_fork
from kohakuterrarium.session.store.records.conversation.lines import (
    LineLostError,
    LineRow,
    Lines,
)
from kohakuterrarium.session.store.records.conversation.snapshot import unreadable_rows

NOTHING = {"compact_count": 0, "last_compact_time": 0.0}


def user(text):
    return {"role": "user", "content": text}


def row(of, *pieces, path=((1, 1),), after=0, **more):
    return LineRow(of, list(pieces), [list(p) for p in path], after, NOTHING, **more)


def texts(store, agent="a", number=0):
    return [m["content"] for m in store.lines.read(agent, number).messages]


def test_a_row_names_what_it_has_of_an_earlier_one(store):
    lines = store.lines
    assert (lines.last("a"), lines.read("a")) == (0, None)
    first = lines.add("a", row(0, user("one"), user("two"), user("three")))
    second = lines.add("a", row(first, (0, 3), user("four")))
    summed_up = lines.add("a", row(second, user("sum"), (2, 4)))
    other = lines.add("a", row(first, (0, 1), user("two b"), path=((1, 2),)))
    lines.add("a:b", row(0, user("of another")))
    assert texts(store, number=second) == ["one", "two", "three", "four"]
    assert texts(store, number=summed_up) == ["sum", "three", "four"]
    assert texts(store) == ["one", "two b"]
    assert lines.read("a").path == {1: 2}
    assert [number for number, _ in lines.heads("a")] == [
        other,
        summed_up,
        second,
        first,
    ]
    assert sorted(lines.agents()) == ["a", "a:b"]


# Files of today are read by every later KT, so this is what stands in them.
def test_the_form_of_a_row_is_fixed(tmp_path):
    path = tmp_path / "s.kohakutr"
    with closing(SessionStore(path)) as store:
        store.lines.add("a", row(0, user("hi"), after=3))
        turns = [(1, 1), (2, 1), (3, 1), (5, 1), (6, 2)]
        more = {"path": turns, "after": 4, "upto": 9, "cutoff": 2}
        store.lines.add("a", row(1, (0, 1), user("ho"), **more))
        assert store.lines.read("a").row["path"] == [list(pair) for pair in turns]
    with closing(sqlite3.connect(path)) as raw:
        found = raw.execute("SELECT key, value FROM messages ORDER BY key").fetchall()
    keys = [key.decode() if isinstance(key, bytes) else key for key, _ in found]
    assert keys == ["l:a:00000001", "l:a:00000002"]
    # The vault puts the kind of the value in front of it.
    unpack = DataPacker("msgpack").unpack
    first, second = (unpack(value, value.index(b"\xa5after") - 1) for _, value in found)
    assert first == {
        "of": 0,
        "pieces": [{"role": "user", "content": "hi"}],
        "path": [[1, 1, 1]],
        "after": 3,
        "compact": NOTHING,
    }
    assert second["pieces"] == [[0, 1], {"role": "user", "content": "ho"}]
    # What differs from the row before: one turn stays, and these runs follow.
    assert second["turns"] == [1, [2, 3, 1], [5, 5, 1], [6, 6, 2]]
    assert not {"path", "compact"} & second.keys()
    assert (second["of"], second["upto"], second["cutoff"]) == (1, 9, 2)


def test_a_long_history_with_many_branches_costs_a_step_no_more_than_a_short_one(store):
    """Each row told its whole branch: a file of 300 edits was twice as large."""
    path, sizes = [], []
    number = store.lines.add("a", row(0, user("0"), path=path))
    for turn in range(1, 700):
        path = [*path, (turn, 1 + turn % 2)]
        number = store.lines.add("a", row(number, (0, turn), user("t"), path=path))
        sizes.append(len(str(store.messages[f"l:a:{number:08d}"])))
    assert max(sorted(sizes)[:-3]) < 2 * min(sizes)
    again = Lines(store.messages)
    assert again.read("a").row["path"] == [list(pair) for pair in path]
    rows = dict(again.heads("a"))
    assert [len(rows[at]["path"]) for at in sorted(rows)] == list(range(700))


def test_the_newest_time_of_the_sent_prompt_is_read(store):
    """By it KT knows whether the cache of the provider still has the conversation."""
    sent = {"text": "t", "id": "i"}
    prompt = {
        "role": "system",
        "content": "p",
        "metadata": {SENT_KEY: {**sent, "at": 5}},
    }
    store.lines.add("a", row(0, prompt))
    store.lines.add("a", row(1, (0, 1), user("one")))
    assert _sent(store) == {**sent, "at": 5}
    store.lines.add("a", row(2, (0, 2), user("two"), sent_at=9))
    assert _sent(store) == {**sent, "at": 9}
    store.lines.add("a", row(3, (0, 3), sent={**sent, "id": "j"}, sent_at=11))
    assert _sent(store) == {**sent, "id": "j", "at": 11}


def _sent(store):
    return store.lines.read("a").messages[0]["metadata"][SENT_KEY]


def test_what_was_forgotten_is_gone_and_its_numbers_are_not_used_again(open_store):
    store = open_store()
    for text in ("one", "two"):
        store.lines.add("a", row(0, user(text)))
    store.lines.remove("a")
    assert (store.lines.last("a"), store.lines.agents()) == (0, [])
    store.close()
    store = open_store()
    assert store.load_conversation("a") is None
    assert store.lines.add("a", row(0, user("anew"))) == 3
    assert texts(store) == ["anew"]


def test_a_reader_during_a_write_takes_no_row_away(store):
    """Its look into the file is older than the row that another thread wrote."""

    class Table:
        put_many, get_many = store.messages.put_many, store.messages.get_many
        meanwhile = [user("two")]

        def keys(self, *args, **options):
            found = list(store.messages.keys(*args, **options))
            if self.meanwhile:
                lines.add("a", row(1, (0, 1), self.meanwhile.pop()))
            return iter(found)

    store.lines.add("a", row(0, user("one")))
    lines = Lines(Table())
    lines.last("a")
    assert lines.add("a", row(2, (0, 2), user("three"))) == 3
    assert [m["content"] for m in lines.read("a").messages] == ["one", "two", "three"]


def test_a_damaged_row_costs_only_what_is_made_of_it(open_store, damage):
    store = open_store()
    store.lines.add("a", row(0, user("one")))
    lost = store.lines.add("a", row(1, (0, 1), user("two")))
    store.lines.add("a", row(1, (0, 1), user("other")))
    store.lines.add("a", row(lost, (0, 2), user("three")))
    store.close()
    damage(store.path, "messages", "l:a:00000002")
    store = open_store()
    assert texts(store, number=3) == ["one", "other"]
    with pytest.raises(LineLostError):
        store.lines.read("a")
    assert unreadable_rows(store, "a") == ["l:a:00000002"]


@pytest.mark.parametrize(
    ("at", "kept"),
    [
        pytest.param(6, ["sum", "u3", "a3"], id="at the end"),
        pytest.param(5, ["u1", "a1", "u2", "u3"], id="before the summary"),
        pytest.param(3, ["u1", "a1"], id="when a message was heard but not yet taken"),
        pytest.param(1, ["u1"], id="within the first turn"),
    ],
)
def test_a_fork_takes_along_what_was_known_by_then(open_store, tmp_path, at, kept):
    source = open_store()
    source.init_meta("s", "agent", "", "", ["a"])
    for turn, kind in (
        (1, "user_message"),
        (1, "text_chunk"),
        (2, "processing_start"),
        (2, "user_message"),
        (3, "user_message"),
        (3, "compact_complete"),
    ):
        source.append_event("a", kind, {"content": "x"}, turn_index=turn, branch_id=1)
    two, three = ((1, 1), (2, 1)), ((1, 1), (2, 1), (3, 1))
    add = source.lines.add
    add("a", row(0, user("u1"), after=1))
    add("a", row(1, (0, 1), user("a1"), after=2))
    add("a", row(2, (0, 2), user("u2"), path=two, after=2, upto=4))
    add("a", row(3, (0, 3), user("u3"), path=three, after=5))
    add("a", row(4, user("sum"), (3, 4), user("a3"), path=three, after=6))
    perform_fork(source, str(tmp_path / "child.kohakutr"), at_event_id=at).close()
    assert texts(source) == ["sum", "u3", "a3"]
    assert texts(open_store("child.kohakutr")) == kept
