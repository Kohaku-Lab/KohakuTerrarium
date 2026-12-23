"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.frame.live_row`."""

import pytest
from kohakutui import App
from kohakutui.ui import Composer

from kohakuterrarium.builtins.ktui.frame.live_row import LiveRow


@pytest.fixture
def app():
    app = App(backend="test", size=(60, 12), mode="fullscreen")
    app.start()
    app.bottom.add(Composer(boxed=True))
    yield app
    app.stop()


def rows(app):
    """What is above the input box, and the row the box starts in."""
    app.sync()
    screen = app.screen()
    box = next(i for i, line in enumerate(screen) if "╭" in line)
    return screen[box - 1].strip(), box


def test_the_row_is_kept_while_nothing_is_said(app):
    row = LiveRow(app)
    row.keep(True)
    text, box = rows(app)
    assert text == ""
    row.start()
    row.say("writing write · 2.0k chars")
    text, working = rows(app)
    assert "kohakUwUing · writing write · 2.0k chars" in text and working == box
    row.say()
    assert "writing" not in rows(app)[0]
    row.stop()
    assert rows(app) == ("", box)


def test_what_else_runs_is_said_with_and_without_a_turn(app):
    row = LiveRow(app)
    row.keep(True, "2 running")
    assert rows(app)[0] == "2 running"
    row.start()
    assert "kohakUwUing · 2 running" in rows(app)[0]
    row.keep(True)
    assert "running" not in rows(app)[0]
    row.stop()
    assert rows(app)[0] == ""


def test_a_page_in_the_conversations_place_hides_it(app):
    row = LiveRow(app)
    row.keep(True, "1 running")
    row.show(False)
    row.start()
    assert rows(app)[0] == "", "nor what starts meanwhile"
    row.show(True)
    assert "kohakUwUing · 1 running" in rows(app)[0]


def test_inline_nothing_is_kept(app):
    row = LiveRow(app)
    row.keep(False)
    before = row._rest
    row.start()
    row.stop()
    assert before is None and row._rest is None
