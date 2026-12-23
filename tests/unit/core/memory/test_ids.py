"""Unit tests for :mod:`kohakuterrarium.core.memory.ids`."""

import pytest

from kohakuterrarium.core.memory.ids import GONE, gone_id, new_id, split_id


@pytest.mark.parametrize("place", ["kept", "team"])
def test_the_deletion_names_what_it_ended(place):
    change_id = new_id(place, "a:b")
    found, mark, name = split_id(change_id)
    assert (found, name) == (place, "a:b")
    assert split_id(gone_id(change_id)) == (place, GONE + mark, "a:b")
    assert new_id(place, "a:b") != change_id


def test_an_id_of_a_session_note_has_no_parts():
    assert split_id("n123") == split_id("told:kept:1:a") == ("", "", "")
