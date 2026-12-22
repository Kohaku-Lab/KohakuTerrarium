"""Canonical tool identities and their legacy UI labels."""

import pytest

from kohakuterrarium.core.jobs.label import (
    canonical_tool_name,
    delivery_labels,
    delivery_summary,
    make_job_label,
)


@pytest.mark.parametrize("name", ["web_search", "mcp__server_tool", "read-file"])
def test_canonical_name_round_trips_display_label(name):
    canonical, label = make_job_label(f"{name}_abc123ff")
    assert canonical == name
    assert canonical_tool_name(label) == name
    assert canonical_tool_name(name) == name


@pytest.mark.parametrize("name", ["tool[custom]", "tool[abc12]", "tool_suffix", ""])
def test_unrecognized_names_remain_unchanged(name):
    assert canonical_tool_name(name) == name


def test_delivery_labels_prefer_the_list_and_split_a_joined_label():
    assert delivery_labels({"labels": ["a[000001]", "b[000002]"], "label": "x"}) == [
        "a[000001]",
        "b[000002]",
    ]
    assert delivery_labels({"label": "bash[aaaaaa], read[bbbbbb]"}) == [
        "bash[aaaaaa]",
        "read[bbbbbb]",
    ]
    assert delivery_labels({"job_id": "bash_1"}) == ["bash_1"]
    assert delivery_labels({}) == []


def test_delivery_summary_counts_by_tool_most_frequent_first():
    labels = ["bash[6ebd80]", "read[fbce44]", "read[0e88b3]", "write[53aa41]"]
    assert delivery_summary(labels) == "read ×2 · bash ×1 · write ×1"
    assert delivery_summary(["bash[6ebd80]"]) == "bash[6ebd80]"
    assert delivery_summary([]) == ""
