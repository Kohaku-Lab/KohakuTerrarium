"""Which creature is in view, and whom ``@name`` writes to."""

import pytest

from kohakuterrarium.builtins.cli_rich.focus import FocusController, parse_at_name


@pytest.mark.parametrize(
    "in_view, gone, then", [("b", "c", "b"), ("b", "b", "c"), ("c", "c", "b")]
)
def test_when_a_creature_goes_its_neighbour_is_in_view(in_view, gone, then):
    focus = FocusController(creature_ids=["a", "b", "c"], focus_id=in_view)
    assert focus.remove(gone) == focus.focus_id == then


def test_it_goes_round_and_an_unknown_one_changes_nothing():
    focus = FocusController(creature_ids=["a", "b"], focus_id="gone")
    assert [focus.focus_id, focus.next(), focus.next(), focus.prev()] == list("abab")
    assert focus.set("nobody") is False and focus.focus_id == "b"
    focus.remove("a")
    assert focus.remove("b") == focus.next() == focus.prev() == ""
    focus.add("c")
    assert focus.focus_id == "c"


@pytest.mark.parametrize(
    "text, name, payload",
    [
        ("@physics what's up?", "physics", "what's up?"),
        ("   @agent-1.scout hi", "agent-1.scout", "hi"),
        ("@bob one\ntwo", "bob", "one\ntwo"),
        ("@all stop", "all", "stop"),
    ],
)
def test_a_name_in_front_says_whom_it_is_for(text, name, payload):
    target = parse_at_name(text)
    assert (target.name, target.payload) == (name, payload)
    assert target.is_broadcast is (name == "all")


@pytest.mark.parametrize("text", ["", "hello", "@physics", "@physics  ", "a @bob b"])
def test_without_a_name_and_words_it_is_for_the_one_in_view(text):
    assert parse_at_name(text) is None
