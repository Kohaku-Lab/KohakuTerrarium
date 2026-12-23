"""``studio/manage/record/log.py``."""

from kohakuterrarium.studio.manage.record.log import EntryLog


def test_entries_are_numbered_paged_and_read_again(tmp_path):
    log = EntryLog(tmp_path / "log")
    for word in "abc":
        log.append({"word": word})
    again = EntryLog(tmp_path / "log")
    assert again.last_seq == 3
    assert [e["word"] for e in again.after(1)] == ["b", "c"]
    assert [e["word"] for e in again.page(2)] == ["c", "b"]
    assert [e["word"] for e in again.page(5, before=2)] == ["a"]


def test_a_line_cut_by_a_crash_is_skipped_and_does_not_eat_the_next(tmp_path):
    path = tmp_path / "log"
    EntryLog(path).append({"word": "a"})
    with open(path, "ab") as file:
        file.write(b'{"seq": 2, "wo')
    log = EntryLog(path)
    log.append({"word": "b"})
    assert [(e["seq"], e["word"]) for e in EntryLog(path).after(0)] == [
        (1, "a"),
        (2, "b"),
    ]


def test_an_old_log_is_cut_when_it_is_opened_and_keeps_its_numbers(tmp_path):
    log = EntryLog(tmp_path / "log", keep=10)
    for number in range(16):
        log.append({"n": number})
    assert len(log.after(0)) == 16
    cut = EntryLog(tmp_path / "log", keep=10)
    assert [e["n"] for e in cut.after(0)] == list(range(6, 16))
    assert cut.append({})["seq"] == 17
