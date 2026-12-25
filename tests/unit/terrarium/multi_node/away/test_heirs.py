"""Unit tests for :mod:`kohakuterrarium.terrarium.multi_node.away.heirs`."""

import pytest

from kohakuterrarium.laboratory.delivery.shelf import MessageShelf
from kohakuterrarium.terrarium.multi_node.away.heirs import Heirs


@pytest.fixture
def shelf(tmp_path):
    shelf = MessageShelf(tmp_path / "waiting.db")
    yield shelf
    shelf.close()


def _next_process(shelf):
    """The heirs as another process on the same file finds them."""
    other = MessageShelf(shelf.path)
    heirs = Heirs()
    heirs.keep_on(other.line("heirs"))
    other.close()
    return heirs


def test_the_next_process_knows_who_inherited_until_the_graph_is_settled(shelf):
    heirs = Heirs()
    heirs.add(("early",), "lead", {"g1"})
    heirs.keep_on(shelf.line("heirs"))
    heirs.add(("late", "late-before"), None, {"g1", "g2"})
    expected = {"early": "lead", "late": None, "late-before": None}
    assert _next_process(shelf).known == heirs.known == expected

    heirs.settle({"g1", "unknown"})
    after = _next_process(shelf)
    assert after.known == {"late": None, "late-before": None}
    after.keep_on(shelf.line("heirs"))
    after.settle({"g2"})
    assert not after and not _next_process(shelf)
    # The process that saw the removals still knows them.
    assert heirs.known == expected


def test_a_removal_that_no_graph_waits_for_is_not_written(shelf):
    heirs = Heirs()
    heirs.keep_on(shelf.line("heirs"))
    heirs.add(("gone",), "lead")
    assert heirs.known == {"gone": "lead"}
    assert not heirs and not shelf.path.exists()


def test_what_waits_for_an_heir_waits_for_the_one_after_it(shelf):
    heirs = Heirs()
    heirs.keep_on(shelf.line("heirs"))
    heirs.add(("middle",), "above", {"g1"})
    heirs.add(("above",), "lead")
    assert _next_process(shelf).known == {"middle": "above", "above": "lead"}
    heirs.settle({"g1"})
    assert not _next_process(shelf).known


def test_what_cannot_be_read_does_not_hide_the_others(shelf):
    line = shelf.line("heirs")
    line.put({"ids": ["gone"]})
    line.put({"ids": ["middle"], "heir": "lead", "graphs": ["g1"]})
    assert _next_process(shelf).known == {"middle": "lead"}
