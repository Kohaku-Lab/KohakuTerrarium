"""``studio/gems/book``: what several Gems and their user write about the user."""

import threading
from datetime import date

import pytest

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.studio.gems.book import told
from kohakuterrarium.studio.gems.book.model import PORTRAIT, Line, Page
from kohakuterrarium.studio.gems.book.store import (
    BOOK_FILE,
    KEPT_S,
    LineChangedError,
    UserBook,
)

RUBY, JADE = {"id": "ruby", "name": "Ruby"}, {"id": "jade", "name": "Jade"}


def _texts(book: UserBook) -> dict[str, list[str]]:
    return {p.title or p.id: [line.text for line in p.shown] for p in book.read()}


def test_two_that_write_at_once_lose_nothing(tmp_path):
    def writes(who, book):
        for number in range(20):
            book.add("Mum", f"{who['id']} {number}", now=number, by=who)

    # As in two processes: each has the file open for itself.
    threads = [
        threading.Thread(target=writes, args=(who, UserBook(tmp_path)))
        for who in (RUBY, JADE)
    ]
    for one in threads:
        one.start()
    for one in threads:
        one.join(60)
    book = UserBook(tmp_path)
    (page,) = book.read()
    assert len(page.lines) == len({line.id for line in page.lines}) == 40
    assert {line.text for line in page.lines} == {
        f"{who} {number}" for who in ("ruby", "jade") for number in range(20)
    }


def test_what_changed_stays_behind_the_new(tmp_path):
    book = UserBook(tmp_path)
    line = book.add("Habits", "Drinks latte", now=1, by=RUBY)
    assert book.add("habits", " Drinks  latte ", now=2, by=JADE).id == line.id
    changed = book.change(line.id, text="Drinks black coffee", now=3, was=line.text)
    assert (changed.by, changed.at) == (None, 3)
    with pytest.raises(LineChangedError) as stopped:
        book.change(line.id, text="Drinks tea", now=4, by=JADE, was="Drinks latte")
    assert stopped.value.line.text == "Drinks black coffee"
    said = told.page_text(book.find("Habits"), None)
    assert "your user" in said and '[before: "Drinks latte"]' in said

    book.remove(line.id, now=5, by=JADE)
    assert _texts(book) == {"Habits": []} and told.view(book.pages, {}, "", {}) == []
    with pytest.raises(NotFoundError):
        book.change(line.id, text="x", now=6)
    book.restore(line.id, now=6)
    # Another page takes it along with all it said.
    book.change(line.id, page="Breakfast", now=7)
    again = UserBook(tmp_path)
    assert _texts(again) == {"Habits": [], "Breakfast": ["Drinks black coffee"]}
    assert again.pages[1].lines[0].before[0]["text"] == "Drinks latte"
    assert again.rename(again.pages[-1].id, "Mornings", now=8).title == "Mornings"


def test_what_is_taken_out_leaves_the_file_after_a_week(tmp_path):
    book = UserBook(tmp_path)
    book.add("Mum", "Likes orchids", now=1)
    secret = book.add("Doctor", "Has asthma", now=1)
    book.change(secret.id, text="Is ill", now=2)
    book.remove(secret.id, now=10)

    def kept():
        return (tmp_path / BOOK_FILE).read_text("utf-8")

    book.tidy(10 + KEPT_S)
    assert "Has asthma" in kept()
    book.restore(secret.id, now=10 + KEPT_S)
    book.remove(secret.id, now=20)
    # At a start or a wake, and at any change.
    book.tidy(21 + KEPT_S)
    assert _texts(UserBook(tmp_path)) == {"Mum": ["Likes orchids"]}
    assert not {"asthma", "ill", "Doctor"} & set(kept().replace('"', " ").split())

    line = book.pages[0].lines[0]
    for number in range(9):
        book.change(line.id, text=f"Likes {number}", now=number)
    assert [one["text"] for one in line_of(book).before] == [
        f"Likes {number}" for number in range(3, 8)
    ]


def line_of(book: UserBook) -> Line:
    return book.pages[0].lines[0]


def test_a_book_nobody_can_read_is_kept(tmp_path):
    (tmp_path / BOOK_FILE).write_text("{ half", "utf-8")
    book = UserBook(tmp_path)
    book.add(PORTRAIT, "Likes short answers", now=1)
    kept = [one.read_text("utf-8") for one in tmp_path.glob("*.damaged-*")]
    assert kept == ["{ half"] and _texts(book) == {PORTRAIT: ["Likes short answers"]}


@pytest.mark.parametrize(
    ("due", "today", "day"),
    [
        ("2027-01-03", "2026-12-30", "2027-01-03"),
        ("2027-01-03", "2027-01-04", None),
        ("01-03", "2026-12-30", "2027-01-03"),
        ("01-03", "2027-01-03", "2027-01-03"),
        ("02-29", "2027-01-01", "2027-02-28"),
        ("02-29", "2028-01-01", "2028-02-29"),
        ("", "2027-01-01", None),
    ],
)
def test_the_next_day_of_a_line(due, today, day):
    line = Line("l1", "x", 0, due=due)
    found = line.next_due(date.fromisoformat(today))
    assert found == (day and date.fromisoformat(day))


@pytest.mark.parametrize("due", ["2027-02-30", "next week", "13-01", "1-3"])
def test_a_day_that_is_none_is_said_at_once(tmp_path, due):
    with pytest.raises(InvalidRequestError):
        UserBook(tmp_path).add("Mum", "Birthday", now=1, due=due)
    assert not (tmp_path / BOOK_FILE).exists()


def test_a_day_that_comes_has_one_reader():
    today = date(2026, 12, 30)
    lines = [
        Line("l1", "Birthday", 0, RUBY, due="01-03"),
        Line("l2", "Moves out", 0, None, due="2027-01-04"),
        Line("l3", "Sits an exam", 0, {"id": "gone", "name": "Opal"}, due="12-31"),
        Line("l4", "Goes to Japan", 0, RUBY, due="2027-03-01"),
        Line("l5", "Pays the rent", 0, JADE, due="2027-01-10", ahead=20),
    ]
    pages = [Page("p1", "Mum", lines)]

    def told_to(reader, other):
        return [
            m.split()[0] for m, _words in told.coming(pages, reader, [other], today)
        ]

    # What nobody here wrote goes to the first of them.
    assert told_to("ruby", "jade") == ["l1"]
    assert told_to("jade", "ruby") == ["l3", "l2", "l5"]


def test_a_day_that_the_user_moved_is_news(tmp_path):
    book = UserBook(tmp_path)
    line = book.add("Mum", "Birthday", now=1, by=RUBY, due="01-03")
    book.change(line.id, now=5, due="01-04")
    (said,) = told.news(book.pages, "ruby", 2)
    assert said.index("01-04") < said.index("01-03")


def test_what_is_always_in_view_stays_short():
    portrait = Page(PORTRAIT, "", [Line(f"l{n}", f"{n} " * 60, n) for n in range(30)])
    pages = [portrait] + [
        Page(f"p{n}", f"Subject {n}", [Line(f"x{n}", "y", n)]) for n in range(90)
    ]
    text = told.always_in_view(pages)
    assert len(text) < 3200 and "and 30 more" in text
    # The newest are the ones that stay.
    assert "29 29" in text and "Subject 89" in text and "Subject 3;" not in text
