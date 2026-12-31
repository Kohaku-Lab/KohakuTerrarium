"""Where everything stands in full screen, by the columns of the terminal."""

import threading

import pytest
from kohakutui import App, Command
from kohakutui.ui import Composer, Text

from kohakuterrarium.terminal.ktui.frame.areas import (
    RAIL,
    READ,
    SIDE,
    chat,
    listed,
    picture,
    records,
)
from kohakuterrarium.terminal.ktui.frame.around import around

BESIDE = (RAIL, SIDE, "work", "views", "about")


@pytest.fixture
def widths():
    """The columns each area has in a layout; none of those that are not shown."""
    app = App(backend="test", size=(120, 20), mode="fullscreen").start()
    app.bottom.add(Composer(boxed=True))
    for name in BESIDE:
        app.area(name).add(Text(name))
    told = threading.Event()
    app.commands.add(Command("told", keys="f24", run=told.set))

    def lay_out(layout: dict, total: int) -> dict[str, int]:
        app.inject({"resize": (total, 20)})
        app.layout = layout
        app.sync()
        # what the areas were told of their sizes came before this key
        told.clear()
        app.inject({"key": "f24"})
        assert told.wait(30)
        shown = {name: app.area(name) for name in (*BESIDE, READ)}
        return {n: a.columns for n, a in shown.items() if a.shown and a.columns}

    yield lay_out
    app.stop()


def test_the_conversation_has_the_room_of_a_wide_terminal(widths):
    got = widths(chat({}), 240)
    assert got.keys() == {RAIL, READ, SIDE} and got[SIDE] <= 64


@pytest.mark.parametrize(
    "rows, chat_tabs, gone",
    [
        (24, True, set()),
        (18, False, set()),
        (17, False, {"page_tabs"}),
        (10, False, {"page_tabs", "frame"}),
        (10, True, {"page_tabs", "frame", "chat_tabs"}),
        (8, False, {"page_tabs", "frame", "key_line"}),
        (1, True, {"page_tabs", "frame", "chat_tabs", "key_line"}),
    ],
)
def test_a_short_terminal_leaves_the_rows_to_the_conversation(rows, chat_tabs, gone):
    left = vars(around(rows, chat_tabs))
    assert {name for name, there in left.items() if not there} == gone


def test_what_the_user_made_of_a_column_is_kept(widths):
    before = widths(chat({}), 200)
    dragged = widths(chat({RAIL: {"width": before[RAIL] + 12}}), 200)
    assert dragged[RAIL] > before[RAIL] and dragged[READ] < before[READ]
    folded = widths(chat({RAIL: {"width": 40, "collapsed": True}}), 200)
    assert RAIL not in folded and folded[READ] > before[READ]


@pytest.mark.parametrize("inside", [False, True])
def test_a_narrow_terminal_shows_a_list_or_what_it_is_on(widths, inside):
    one = {READ} if inside else {"work"}
    assert widths(listed("work", inside), 80).keys() == one
    one = {READ} if inside else {"work", "views"}
    assert widths(records("work", inside), 80).keys() == one
    assert widths(listed("work", inside), 100).keys() == {"work", READ}
    assert widths(records("work", inside), 100).keys() == {"work", "views", READ}


def test_the_words_about_the_picture_stand_beside_it_where_there_is_room(widths):
    assert widths(picture(), 99).keys() == {READ}
    assert widths(picture(), 100).keys() == {READ, "about"}
