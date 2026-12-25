"""Unit tests for :mod:`kohakuterrarium.laboratory.delivery.shelf`."""

import sqlite3
import threading

from kohakuterrarium.laboratory.delivery.shelf import MessageShelf


def _line(path):
    return MessageShelf(path).line("test")


def _kept(shelf):
    return [(one.number, one.message) for one in shelf.everything()]


def test_messages_stay_in_order_for_the_next_process(tmp_path):
    path = tmp_path / "deep" / "waiting.db"
    shelf = _line(path)
    first, second, third = (shelf.put({"text": text}) for text in ("é 一", "b", "c"))
    shelf.change(second, {"text": "changed"})
    shelf.take_off(third)
    shelf.shelf.close()

    again = _line(path)
    assert _kept(again) == [(first, {"text": "é 一"}), (second, {"text": "changed"})]
    # The number of a message that is gone is not given again.
    assert again.put({"text": "d"}) > third
    again.shelf.close()


def test_nothing_is_made_before_the_first_message(tmp_path):
    shelf = _line(tmp_path / "deep" / "waiting.db")
    assert shelf.everything() == []
    shelf.take_off(1)
    assert not shelf.is_gone(1)
    shelf.shelf.close()
    assert not (tmp_path / "deep").exists()


def test_a_message_that_another_process_sent_is_gone(tmp_path):
    ours, theirs = (_line(tmp_path / "waiting.db") for _ in range(2))
    number = ours.put({"text": "a"})
    assert _kept(theirs) == [(number, {"text": "a"})]
    assert not ours.is_gone(number)
    theirs.take_off(number)
    assert ours.is_gone(number)
    ours.shelf.close()
    theirs.shelf.close()


def test_threads_that_read_at_once_get_their_own_answers(tmp_path):
    shelf = _line(tmp_path / "waiting.db")
    here = [shelf.put({"text": str(n)}) for n in range(5)]
    gone = shelf.put({"text": "gone"})
    shelf.take_off(gone)
    wrong = []

    def read(turn):
        for n in range(1500):
            try:
                if shelf.is_gone(here[(turn + n) % 5]) or not shelf.is_gone(gone):
                    wrong.append("another answer")
                if n % 10 == 0 and [one.number for one in shelf.everything()] != here:
                    wrong.append("another list")
            except Exception as exc:
                wrong.append(repr(exc))

    threads = [threading.Thread(target=read, args=(turn,)) for turn in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    shelf.shelf.close()
    assert set(wrong) == set()


def test_a_disk_that_fails_only_keeps_nothing(tmp_path):
    path = tmp_path / "waiting.db"
    path.write_bytes(b"not a database, and long enough to be looked at" * 10)
    shelf = _line(path)
    assert shelf.put({"text": "a"}) is None
    assert shelf.everything() == [] and not shelf.is_gone(1)
    shelf.shelf.close()


def test_a_row_that_cannot_be_read_does_not_hide_the_others(tmp_path):
    path = tmp_path / "waiting.db"
    shelf = _line(path)
    shelf.put({"text": "a"})
    shelf.put({"text": "b"})
    with sqlite3.connect(path) as db:
        db.execute("UPDATE waiting SET message = '{' WHERE number = 1")
    db.close()
    assert [one.message for one in shelf.everything()] == [{"text": "b"}]
    shelf.shelf.close()


def test_a_closed_shelf_keeps_what_it_has(tmp_path):
    path = tmp_path / "waiting.db"
    shelf = _line(path)
    number = shelf.put({"text": "a"})
    shelf.shelf.close()
    shelf.take_off(number)
    assert shelf.put({"text": "b"}) is None
    again = _line(path)
    assert _kept(again) == [(number, {"text": "a"})]
    again.shelf.close()


def test_it_works_in_another_thread_than_it_was_made_in(tmp_path):
    shelf = _line(tmp_path / "waiting.db")
    maker = threading.Thread(target=shelf.put, args=({"text": "a"},))
    maker.start()
    maker.join()
    assert [one.message for one in shelf.everything()] == [{"text": "a"}]
    shelf.shelf.close()


def test_each_kind_of_message_has_a_line_of_its_own(tmp_path):
    shelf = MessageShelf(tmp_path / "waiting.db")
    one, other = shelf.line("one"), shelf.line("other")
    one.put({"text": "a"})
    other.put({"text": "b"})
    assert [kept.message for kept in one.everything()] == [{"text": "a"}]
    assert [kept.message for kept in other.everything()] == [{"text": "b"}]
    shelf.close()


def test_a_message_that_is_no_json_is_not_kept(tmp_path):
    line = _line(tmp_path / "waiting.db")
    assert line.put({"text": object()}) is None
    number = line.put({"text": "a"})
    line.change(number, {"text": object()})
    assert _kept(line) == [(number, {"text": "a"})]
    line.shelf.close()
