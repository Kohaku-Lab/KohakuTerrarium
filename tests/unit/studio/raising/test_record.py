"""What Studio remembers of a creature outlasts the end of KT."""

import threading
from concurrent.futures import ThreadPoolExecutor

from kohakuterrarium.studio.raising import record
from kohakuterrarium.studio.raising.record import Raised, Records


def test_a_record_comes_back_as_it_was(tmp_path):
    """The keeper compares ``heard`` with the turns of the trial after a restart too."""
    kept = Records.at(tmp_path / "sessions")
    one = kept.of(tmp_path / "creatures" / "bird")
    one.trial, one.heard, one.works_in = "a.kohakutr", 3, str(tmp_path)
    kept.save()
    back = Records.at(tmp_path / "sessions").of(tmp_path / "creatures" / "bird")
    again = Raised(one.folder, trial="a.kohakutr", heard=3, works_in=str(tmp_path))
    assert back == again


def test_what_another_process_wrote_is_not_written_over(tmp_path):
    """The server joins the records of accounts while the node of one has Studio open."""
    bird, fish, crab = (
        tmp_path / "creatures" / one for one in ("bird", "fish", "crab")
    )
    node = Records.at(tmp_path / "sessions")
    node.of(bird).trial = "bird-1.kohakutr"
    node.save()
    held = node.of(fish)

    server = Records.at(tmp_path / "sessions")
    server.of(bird).keeper = "keeper.kohakutr"
    server.of(fish).trial = "fish-of-before.kohakutr"
    server.save()

    node.of(crab).trial = "crab.kohakutr"
    node.save()
    saved = Records.at(tmp_path / "sessions")
    assert held.trial == saved.of(fish).trial == "fish-of-before.kohakutr"
    assert saved.of(crab).trial == "crab.kohakutr"
    both = saved.of(bird)
    assert (both.trial, both.keeper) == ("bird-1.kohakutr", "keeper.kohakutr")


def test_a_file_that_cannot_be_read_takes_no_record_away(tmp_path):
    kept = Records.at(tmp_path / "sessions")
    kept.of(tmp_path / "bird").trial = "a.kohakutr"
    kept.save()
    (kept.home / "raising.json").write_text("{", encoding="utf-8")
    kept.save()
    back = Records.at(tmp_path / "sessions")
    assert back.of(tmp_path / "bird").trial == "a.kohakutr"


def test_a_save_that_began_earlier_does_not_undo_a_later_one(tmp_path, monkeypatch):
    """Fault: the pictures of the page were saved while a creature was made, and it lost
    the wish it goes by."""
    kept = Records.at(tmp_path / "sessions")
    bird = tmp_path / "creatures" / "new-creature"
    kept.keep_look(bird, "ruby")
    writes, began, later = record.write_json, threading.Event(), threading.Event()

    def slowly(path, rows):
        if not began.is_set():
            began.set()
            later.wait(0.3)
        writes(path, rows)

    monkeypatch.setattr(record, "write_json", slowly)
    with ThreadPoolExecutor(1) as other:
        first = other.submit(kept.save)
        assert began.wait(5)
        kept.of(bird).wish = "Sings to me"
        kept.save()
        later.set()
        first.result(5)
    assert Records.at(tmp_path / "sessions").of(bird).called == "Sings to me"
