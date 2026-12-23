"""Unit tests for :mod:`kohakuterrarium.session.memory.results`."""

import time

import pytest

from kohakuterrarium.session.memory.results import HistoryFilter, SearchResult, fuse


@pytest.mark.parametrize(
    "elapsed,labels",
    [(5, {"4s ago", "5s ago"}), (120, {"2m ago"}), (7200, {"2.0h ago"})],
)
def test_age_is_told_in_the_largest_fitting_unit(elapsed, labels):
    result = SearchResult("", 0, 0, "a", "", 0, ts=time.time() - elapsed)
    assert result.age_str in labels


def test_a_result_without_a_time_has_no_age():
    assert SearchResult("", 0, 0, "a", "", 0).age_str == ""


def test_filter_accepts_one_type_or_several():
    assert HistoryFilter.of(types="user").types == ("user",)
    assert HistoryFilter.of(types=["text", "user", "text"]).types == ("text", "user")
    assert HistoryFilter.of(agent=None, tool=None) == HistoryFilter()


def test_filter_refuses_an_unknown_type():
    with pytest.raises(ValueError, match="'tool'.*tool_call"):
        HistoryFilter.of(types=["user", "tool"])


def test_fusion_prefers_rows_found_both_ways():
    ranked = fuse([[(1, 9.0), (2, 8.0)], [(2, 0.9), (3, 0.8)]], 2)
    assert [row for row, _ in ranked] == [2, 1]
