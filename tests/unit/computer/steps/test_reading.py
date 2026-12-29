"""A click on a text: which place is meant, and when nothing is clicked."""

import asyncio

import pytest

from kohakuterrarium.computer.places.protocol import UNREAD, Words
from kohakuterrarium.computer.steps import conditions, reading, run
from kohakuterrarium.computer.steps.check import checked_steps
from kohakuterrarium.computer.steps.kinds import STOP
from kohakuterrarium.computer.steps.run import StepRun, StepStopped
from tests.helpers.computer.fake_computer import SIZE, FakeDesktop, FakeScreen

KEY = {"do": "key", "keys": "a"}


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(run, "SETTLE_STILL_MS", 1.0)
    monkeypatch.setattr(run, "WINDOW_MOMENT_S", 0)
    monkeypatch.setattr(run, "CHECK_S", 0.05)
    monkeypatch.setattr(reading, "READ_AGAIN_S", 0.01)
    monkeypatch.setattr(conditions, "ASK_EVERY_S", 0.01)
    monkeypatch.setattr(conditions, "ENDED_S", 0.03)


@pytest.fixture
def desktop():
    return FakeDesktop()


async def go(desktop, *steps, gate=lambda: None):
    runner = StepRun(FakeScreen(desktop), on_new_window=STOP, gate=gate)
    return await runner.go(checked_steps(list(steps), SIZE))


def on(text, **fields):
    return {"do": "click", "text": text, **fields}


def line(text, x, y, parts=True):
    """A read line of 8 pixels a letter, with the boxes of its words."""
    words, at = [], x
    for word in text.split(" "):
        words.append(Words(word, at, y, 8 * len(word), 12))
        at += 8 * len(word) + 8
    return Words(text, x, y, 8 * len(text), 12, tuple(words) if parts else ())


def clicked(desktop):
    return [(step["x"], step["y"]) for step in desktop.steps if step["do"] == "click"]


async def test_the_place_of_the_text_is_clicked_like_any_point(desktop):
    desktop.words = [line("Save as", 10, 10), line("Close…", 100, 50)]
    report = await go(desktop, on("close", button="right", nth=1, timeout=1), KEY)
    assert report.stopped == ""
    assert desktop.steps[0] == {"do": "click", "button": "right", "x": 124, "y": 56}


async def test_one_word_of_a_line_is_clicked_where_it_stands(desktop):
    desktop.words = [line("File Edit View", 0, 0)]
    await go(desktop, on("Edit"), on("edit view"))
    assert clicked(desktop) == [(56, 6), (76, 6)]


def unspaced(text, *sizes):
    """A line of 20 pixels a sign at (100, 200), in boxes of ``sizes`` signs."""
    parts, at = [], 0
    for size in sizes:
        parts.append(Words(text[at : at + size], 100 + 20 * at, 200, 20 * size, 20))
        at += size
    return Words(text, 100, 200, 20 * len(text), 20, tuple(parts))


@pytest.mark.parametrize(
    ("sizes", "at"),
    [
        ((1, 1, 1, 1, 1, 1), (200, 210)),
        ((4, 2), (200, 210)),
        ((6,), None),
        ((3, 3), None),
    ],
    ids=["a box a sign", "a box of just these", "one box", "boxes cut elsewhere"],
)
async def test_a_word_of_a_line_without_spaces_is_clicked_where_it_stands(
    desktop, sizes, at
):
    desktop.words = [unspaced("是否儲存檔案", *sizes)]
    report = await go(desktop, on("檔案"))
    assert clicked(desktop) == ([at] if at else [])
    assert at or "only part of a longer line" in report.stopped


async def test_the_marks_around_a_text_do_not_count(desktop):
    desktop.words = [unspaced("儲存檔案的位置", *[1] * 7), line("檔案：", 300, 50)]
    await go(desktop, on("檔案"), on("檔案："))
    assert clicked(desktop) == [(312, 56)] * 2


@pytest.mark.parametrize(
    ("until", "goes_on"),
    [
        ({"text": "read"}, False),
        ({"text_gone": "read"}, True),
        ({"text": "Save Close"}, False),
    ],
)
async def test_a_line_that_cannot_be_read_says_no_text(desktop, until, goes_on):
    unread = Words("", 100, 10, 200, 12, unread=True)
    desktop.words = [line("Save", 10, 10), unread, line("Close", 400, 10)]
    report = await go(desktop, {"do": "wait", "until": until, "timeout": 0.05}, KEY)
    assert desktop.steps == ([KEY] if goes_on else [])
    assert goes_on or f"Save {UNREAD} Close" in report.stopped
    report = await go(desktop, on("read"))
    assert clicked(desktop) == [] and "longer line" not in report.stopped
    await go(desktop, on("  "))
    assert clicked(desktop) == []


@pytest.mark.parametrize("text", ["File Edit", "Two lines of one text"])
async def test_a_wait_reads_row_by_row_and_in_the_order_of_the_place(desktop, text):
    desktop.words = [line("Edit View", 60, 10), line("File", 10, 11)]
    desktop.words += [line("Two lines", 10, 40), line("of one text", 10, 60)]
    desktop.words += [line("beside", 300, 40)]
    await go(desktop, {"do": "wait", "until": {"text": text}, "timeout": 0.05}, KEY)
    assert desktop.steps == [KEY]


async def test_a_line_of_these_words_comes_before_a_sentence_with_them(desktop):
    desktop.words = [line("Close the file first", 0, 0), line("[Close]", 200, 100)]
    await go(desktop, on("Close"))
    assert clicked(desktop) == [(228, 106)]


async def test_twice_the_same_clicks_nothing_and_names_the_places(desktop):
    desktop.words = [line("Close", 200, 104), line("Close", 20, 100)]
    desktop.words += [line("Close", 10, 10)]
    report = await go(desktop, on("Close"), KEY)
    assert desktop.steps == [] and report.stopped_at == "1"
    assert "3 times: 1. (30, 16); 2. (40, 106); 3. (220, 110)" in report.stopped
    assert "add nth, or region" in report.stopped
    await go(desktop, on("Close", nth=2), on("Close", nth=3))
    assert clicked(desktop) == [(40, 106), (220, 110)]
    report = await go(desktop, on("Close", nth=4))
    assert "only 3 times" in report.stopped and len(clicked(desktop)) == 2


async def test_a_region_chooses_one_of_two(desktop):
    desktop.words = [line("Close", 10, 10), line("Close", 200, 100)]
    await go(desktop, on("Close", region=[150, 50, 200, 200]))
    assert clicked(desktop) == [(220, 106)]


@pytest.mark.parametrize(
    ("text", "lines", "says"),
    [
        ("Close", [line("Cl0se", 100, 50)], 'alike: "Cl0se" at (120, 56)'),
        ("Close", [line("Closed", 100, 50)], 'alike: "Closed" at (124, 56)'),
        ("Close", [line("Quit", 100, 50)], "cannot be read there; text read: Quit"),
        ("Close", [], "text read: none"),
        (
            "Send",
            [line("Send message", 100, 50, parts=False)],
            'only part of a longer line: "Send message" at (148, 56)',
        ),
    ],
)
async def test_what_is_not_there_for_sure_is_not_clicked(desktop, text, lines, says):
    desktop.words = lines
    report = await go(desktop, on(text), KEY)
    assert desktop.steps == []
    assert says in report.stopped


async def test_a_text_that_comes_later_is_waited_for(desktop, monkeypatch):
    read, words = 0, FakeScreen.words

    async def later(self, region=None):
        nonlocal read
        read += 1
        self.desktop.words = [line("Done", 20, 20)] if read > 3 else []
        return await words(self, region)

    monkeypatch.setattr(FakeScreen, "words", later)
    report = await go(desktop, on("Done", timeout=5))
    assert report.stopped == "" and clicked(desktop) == [(36, 26)]


async def test_a_place_that_changed_while_it_was_read_is_read_again(
    desktop, monkeypatch
):
    desktop.words = [line("Close", 20, 20)]
    read, words = 0, FakeScreen.words

    async def moving(self, region=None):
        nonlocal read
        found = await words(self, region)
        read += 1
        if read == 1:
            self.desktop.paint((0, 0, 100, 60), "black")
            self.desktop.words = [line("Close", 200, 200)]
        return found

    monkeypatch.setattr(FakeScreen, "words", moving)
    await go(desktop, on("Close", timeout=5))
    assert clicked(desktop) == [(220, 206)]


async def test_the_user_ends_the_search_by_taking_over(desktop):
    asked = 0

    def gate():
        nonlocal asked
        asked += 1
        if asked > 3:
            raise StepStopped("the user took over the screen")

    report = await asyncio.wait_for(
        go(desktop, on("Close", timeout=60), KEY, gate=gate), 30
    )
    assert report.stopped == "the user took over the screen" and desktop.steps == []


async def test_a_text_is_gone_when_it_stays_away(desktop, monkeypatch):
    read, words = 0, FakeScreen.words

    async def missed_once(self, region=None):
        nonlocal read
        read += 1
        self.desktop.words = [line("Loading", 0, 0)] if read in (1, 3, 5) else []
        return await words(self, region)

    monkeypatch.setattr(FakeScreen, "words", missed_once)
    gone = {"do": "wait", "until": {"text_gone": "loading"}, "timeout": 5}
    assert (await go(desktop, gone, KEY)).stopped == ""
    assert read > 6


async def test_the_end_may_come_after_the_last_look(desktop, monkeypatch):
    desktop.words = [line("Next", 300, 20)]
    looked, holds = 0, conditions.Judge._reads

    async def slowly(self, wanted, region):
        nonlocal looked
        looked += 1
        if looked == 2:
            desktop.words = [line("The end", 0, 0)]
            return False, ""
        return await holds(self, wanted, region)

    monkeypatch.setattr(conditions.Judge, "_reads", slowly)
    again = {"do": "repeat", "steps": [on("Next")], "until": {"text": "the end"}}
    report = await go(desktop, again, KEY)
    assert report.notes == ["1 repeat: held after round 2"] and report.stopped == ""
    # without the condition the missing text is what ends the list
    report = await go(desktop, {**again, "until": {"text": "never"}})
    assert '"Next" cannot be read' in report.stopped and report.stopped_at == "1.1.1"


async def test_a_repeat_clicks_until_the_text_is_there(desktop):
    page = 1
    desktop.words = [line("Next", 300, 20)]

    def turn(desk, step):
        nonlocal page
        page += 1
        desk.words = [line(f"Page {page} of 4", 0, 0), line("Next", 300 - page, 20)]

    desktop.on["click"] = turn
    again = {"do": "repeat", "steps": [on("Next")], "until": {"text": "page 4 of 4"}}
    report = await go(desktop, again)
    assert report.notes == ["1 repeat: held after round 3"]
    assert clicked(desktop) == [(316, 26), (314, 26), (313, 26)]
    report = await go(desktop, {**again, "until": {"text": "end"}, "times": 2})
    assert report.stopped.startswith("still not so after 2 rounds")
    report = await go(desktop, {"do": "repeat", "steps": [KEY], "times": 3})
    assert report.notes == ["1 repeat: 3 rounds"]
