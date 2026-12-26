"""A row of the palette and of the lists, as it stands on the screen."""

import pytest
from kohakutui import App
from kohakutui.ui import Tree
from rich.cells import cell_len

from kohakuterrarium.terminal.ktui.palette.entry import MIN_NAME, Entry, row


@pytest.fixture
def drawn():
    app = App(backend="test", size=(120, 6), mode="fullscreen").start()
    tree = app.transcript.add(Tree(label_min=MIN_NAME))

    def draw(entry: Entry, width: int, chosen: bool = False) -> str:
        app.inject({"resize": (width, 6)})
        tree.update(items=[row(entry, "0", chosen)])
        app.sync()
        return next(line for line in app.screen() if line.strip())

    yield draw
    app.stop()


@pytest.mark.parametrize("about", ["", "idle", "送審的修改 " * 12, "a long text " * 12])
def test_the_kind_ends_every_row(drawn, about):
    for width in (44, 61, 80, 119):
        line = drawn(Entry("reviewer", about, "creature"), width)
        assert "reviewer" in line and line.endswith("  creature"), line
        assert width - 3 <= cell_len(line) <= width


def test_the_chosen_row_shows_without_colours(drawn):
    """A scheme may draw the list's own cursor as nothing (``terminal`` does)."""
    entry = Entry("reviewer", "idle", "creature", icon="●")
    assert "› ● reviewer" in drawn(entry, 60, chosen=True)
    assert "›" not in drawn(entry, 60)


def test_short_of_room_the_words_go_first_and_the_name_stays(drawn):
    entry = Entry("a-very-long-model-name", "openai", "model for coder")
    assert "openai" in drawn(entry, 70) and "…" not in drawn(entry, 70)
    line = drawn(entry, 34)
    assert "a-very-long-model-name" in line and "openai" not in line
    line = drawn(Entry("Keep p99 under 20 ms " * 3, "", "active"), 50)
    assert "…" in line and line.endswith("  active")
