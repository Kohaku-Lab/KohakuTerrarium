"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.palette.entry`."""

import pytest
from rich.cells import cell_len

from kohakuterrarium.builtins.ktui.palette.entry import MARKS, Entry, row


def _cells(item: dict) -> int:
    """The cells KohakuTUI draws for it."""
    detail = f"  {item['detail']}" if item["detail"] else ""
    return MARKS + cell_len(item["label"] + detail)


@pytest.mark.parametrize("about", ["", "idle", "送審的修改 " * 12, "a long text " * 12])
def test_the_kind_ends_every_row(about):
    for width in range(40, 120):
        item = row(Entry("reviewer", about, "creature"), "0", width)
        assert _cells(item) == width
        assert item["detail"].endswith("creature")


def test_the_chosen_row_shows_without_colours():
    """A scheme may draw the list's own cursor as nothing (``terminal`` does)."""
    entry = Entry("reviewer", "idle", "creature", icon="●")
    assert row(entry, "0", 60, chosen=True)["icon"] == "› ●"
    assert row(entry, "0", 60)["icon"] == "  ●"


def test_a_cut_text_says_so_and_a_whole_one_does_not():
    entry = Entry("reviewer", "送審的修改，每一個都要看", "creature")
    assert "…" in row(entry, "0", 40)["detail"]
    assert "…" not in row(entry, "0", 80)["detail"]


def test_a_very_long_name_is_cut_before_the_kind_goes():
    item = row(Entry("Keep p99 under 20 ms " * 3, "", "active"), "0", 50)
    assert item["label"].endswith("…") and item["detail"].endswith("active")


def test_short_of_room_the_name_stays():
    item = row(Entry("a-very-long-model-name", "openai", "model for coder"), "0", 30)
    assert item["label"] == "a-very-long-model-name"
    assert item["detail"] is None
