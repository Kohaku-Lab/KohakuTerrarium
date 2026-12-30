"""Unit tests for :mod:`kohakuterrarium.core.memory.related`."""

import time

import pytest

from kohakuterrarium.core.memory.model import KEPT, NoteChange
from kohakuterrarium.core.memory.related import out_of_date


@pytest.mark.parametrize(
    "before, now, other, words",
    [
        ("We use Heroku.", "We use Fly.", "push to heroku", ["Heroku"]),
        # the text still tells of the name that another one took the place of
        ("on SQLite", "on Postgres; SQLite locked", "Database: SQLite", ["SQLite"]),
        ("on SQLite", "on SQLite and Redis", "Database: SQLite", []),
        ("- Postgres", "- Python with Postgres", "Database: Postgres", []),
        ("import 40 boats", "import 42 boats", "we have 40 boats", ["40 boats"]),
        ("import 40 boats", "import 42 boats", "we have 140 boats", []),
        ("until January 18", "until January 25", "up on January 18", ["January 18"]),
        ("run club.app:app", "run rowing.app:app", "x club.app:app", ["club.app:app"]),
        ("有40艘船", "有42艘船", "共40艘船", ["40艘"]),
        ("3月18日上線", "3月25日上線", "期限是3月18日", ["3月18日"]),
        ("1. [ ] login\n2. [ ] page", "1. [x] login\n2. [ ] page", "2. [ ] page", []),
    ],
)
def test_what_a_change_replaced_is_found_in_other_notes(before, now, other, words):
    """A corrected value stands on in another note, or one is named for nothing."""
    note = NoteChange(name="plan", text=now, by="user")
    others = [NoteChange(name="plan", text=other, by="user", where=KEPT), note]
    found = out_of_date(before, note, others)
    assert [name for name, _ in found] == words
    assert all(notes == [others[0]] for _, notes in found)


def test_a_long_note_without_spaces_is_compared_at_once():
    """A Chinese note holds up every session of this KT while it is compared."""
    line = "這份計畫由p4-plan決定，三月上線，由大家一起完成，細節之後再補上去"
    before = line * 400
    now = NoteChange(name="plan", text=before.replace("三月", "四月"), by="user")
    begun = time.perf_counter()
    out_of_date(before, now, [now])
    assert time.perf_counter() - begun < 20
