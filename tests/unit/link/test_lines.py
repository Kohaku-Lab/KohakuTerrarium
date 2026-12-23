"""Unit tests for :mod:`kohakuterrarium.link.lines`."""

from kohakuterrarium.link.client import DEFAULT_URL
from kohakuterrarium.link.lines import join_lines


def test_the_usual_address_is_left_out_only_where_the_program_knows_it():
    here = join_lines("aa-bb", DEFAULT_URL + "/")
    assert here.join == "kt-link join aa-bb"
    assert here.run == f"python kt-link.py join aa-bb --at {DEFAULT_URL}"
    there = join_lines("aa-bb", "http://box:9/")
    assert there.join == "kt-link join aa-bb --at http://box:9"
    assert there.fetch == "curl -fsSO http://box:9/api/link/kt-link.py"
