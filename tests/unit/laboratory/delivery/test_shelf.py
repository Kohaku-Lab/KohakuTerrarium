"""Unit tests for :mod:`kohakuterrarium.laboratory.delivery.shelf`."""

import sqlite3
import threading

from kohakuterrarium.laboratory.delivery.shelf import MessageShelf


def _kept(shelf):
    return [(one.number, one.message) for one in shelf.everything()]


def test_messages_stay_in_order_for_the_next_process(tmp_path):
    path = tmp_path / "deep" / "waiting.db"
    shelf = MessageShelf(path)
    first, second, third = (shelf.put({"text": text}) for text in ("é 一", "b", "c"))
    shelf.change(second, {"text": "changed"})
    shelf.take_off(third)
    shelf.close()

    again = MessageShelf(path)
    assert _kept(again) == [(first, {"text": "é 一"}), (second, {"text": "changed"})]
    # The number of a message that is gone is not given again.
    assert again.put({"text": "d"}) > third
    again.close()


def test_nothing_is_made_before_the_first_message(tmp_path):
    shelf = MessageShelf(tmp_path / "deep" / "waiting.db")
    assert shelf.everything() == []
    shelf.take_off(1)
    assert not shelf.is_gone(1)
    shelf.close()
    assert list(tmp_path.iterdir()) == []


def test_a_message_that_another_process_sent_is_gone(tmp_path):
    ours, theirs = (MessageShelf(tmp_path / "waiting.db") for _ in range(2))
    number = ours.put({"text": "a"})
    assert _kept(theirs) == [(number, {"text": "a"})]
    assert not ours.is_gone(number)
    theirs.take_off(number)
    assert ours.is_gone(number)
    ours.close()
    theirs.close()


def test_a_disk_that_fails_only_keeps_nothing(tmp_path):
    path = tmp_path / "waiting.db"
    path.write_bytes(b"not a database, and long enough to be looked at" * 10)
    shelf = MessageShelf(path)
    assert shelf.put({"text": "a"}) is None
    assert shelf.everything() == [] and not shelf.is_gone(1)
    shelf.close()


def test_a_row_that_cannot_be_read_does_not_hide_the_others(tmp_path):
    path = tmp_path / "waiting.db"
    shelf = MessageShelf(path)
    shelf.put({"text": "a"})
    shelf.put({"text": "b"})
    with sqlite3.connect(path) as db:
        db.execute("UPDATE waiting SET message = '{' WHERE number = 1")
    db.close()
    assert [one.message for one in shelf.everything()] == [{"text": "b"}]
    shelf.close()


def test_a_closed_shelf_keeps_what_it_has(tmp_path):
    path = tmp_path / "waiting.db"
    shelf = MessageShelf(path)
    number = shelf.put({"text": "a"})
    shelf.close()
    shelf.take_off(number)
    assert shelf.put({"text": "b"}) is None
    again = MessageShelf(path)
    assert _kept(again) == [(number, {"text": "a"})]
    again.close()


def test_it_works_in_another_thread_than_it_was_made_in(tmp_path):
    shelf = MessageShelf(tmp_path / "waiting.db")
    maker = threading.Thread(target=shelf.put, args=({"text": "a"},))
    maker.start()
    maker.join()
    assert [one.message for one in shelf.everything()] == [{"text": "a"}]
    shelf.close()
