"""A document trimmed to its recent part before it is written to scrollback."""

import time

import pytest
from kohakutui import App
from kohakutui.ui import Cell, Text

from kohakuterrarium.builtins.ktui.transcript import Transcript


@pytest.fixture
def app():
    app = App(backend="test", size=(60, 12), interrupt="event", mode="fullscreen")
    app.start()
    app.bottom.add(Text("the input"))
    yield app
    app.stop()


def _turns(doc: Transcript, first: int, last: int) -> list:
    nodes = []
    for i in range(first, last):
        for role in ("user", "assistant"):
            node = doc.add(Cell(role=role, children=[Text(f"{role} {i}.")]))
            node.seal()
            nodes.append(node)
    return nodes


def _marker(doc: Transcript, seen: list):
    def mark(turns: int, index: int) -> None:
        seen.append((turns, index))
        node = doc.add_mark(
            Cell(role="system", children=[Text(f"{turns} older")]), turns, index
        )
        node.seal()

    return mark


def _inline(app: App, doc: Transcript) -> str:
    """Everything the terminal holds once the document was shown inline."""
    doc.add(Cell(role="system", children=[Text("the end")])).seal()
    app.show_document(doc)
    app.set_mode("inline")
    end = time.monotonic() + 10
    while time.monotonic() < end:
        text = "\n".join([*app.history(), *app.screen()])
        if "the end" in text:
            return text
        time.sleep(0.02)
    raise AssertionError(text)


class TestTrim:
    def test_only_the_recent_turns_reach_scrollback(self, app):
        doc = Transcript.create(app)
        _turns(doc, 0, 50)
        seen: list = []
        gone = doc.trim((), _marker(doc, seen), keep=10)
        assert seen == [(45, 0)] and len(gone) == 90
        text = _inline(app, doc)
        assert "45 older" in text and "user 45." in text and "assistant 49." in text
        assert "user 44." not in text and "user 0." not in text
        assert text.index("45 older") < text.index("user 45.")

    def test_the_kept_part_starts_with_a_turn(self, app):
        doc = Transcript.create(app)
        _turns(doc, 0, 10)
        seen: list = []
        doc.trim((), _marker(doc, seen), keep=5)
        text = _inline(app, doc)
        assert "assistant 7." not in text and "user 8." in text

    def test_a_short_backlog_is_left_alone(self, app):
        doc = Transcript.create(app)
        _turns(doc, 0, 5)
        assert doc.trim((), pytest.fail, keep=10) == []

    def test_what_scrollback_holds_is_neither_removed_nor_counted(self, app):
        doc = Transcript.create(app)
        doc.set_printing(True)
        _turns(doc, 0, 20)
        assert doc.trim((), pytest.fail, keep=4) == [], "shown inline: nothing is owed"
        doc.set_printing(False)
        _turns(doc, 20, 30)
        seen: list = []
        doc.trim((), _marker(doc, seen), keep=4)
        assert seen == [(8, 40)]
        text = _inline(app, doc)
        assert "user 19." in text and "user 20." not in text and "user 28." in text

    def test_unfinished_cells_stay(self, app):
        doc = Transcript.create(app)
        nodes = _turns(doc, 0, 20)
        gone = doc.trim({nodes[1].id}, _marker(doc, []), keep=4)
        assert nodes[1].id not in gone and nodes[0].id in gone
        assert "assistant 0." in _inline(app, doc)

    def test_trimming_again_adds_up_the_turns(self, app):
        doc = Transcript.create(app)
        _turns(doc, 0, 20)
        seen: list = []
        doc.trim((), _marker(doc, seen), keep=4)
        _turns(doc, 20, 30)
        doc.trim((), _marker(doc, seen), keep=4)
        assert seen == [(18, 0), (28, 0)]
        text = _inline(app, doc)
        assert "28 older" in text and "18 older" not in text

    def test_a_node_taken_from_elsewhere_counts(self, app):
        doc = Transcript.create(app)
        held = app.live.add(Cell(role="tool", children=[Text("a widget")]))
        doc.take(held)
        held.seal()
        _turns(doc, 0, 10)
        assert held.id in doc.trim((), _marker(doc, []), keep=4)
