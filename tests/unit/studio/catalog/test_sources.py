"""What the manifest of a workspace declares, also when it was written by hand."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.studio.catalog.catalog_sources import (
    classify_io,
    workspace_manifest_entries,
)


@pytest.mark.parametrize(
    "text, names", [(":\n: not yaml", []), ("tools: ['no entry', {name: x}]", ["x"])]
)
def test_what_cannot_be_read_hides_nothing_else(tmp_path, text, names):
    (tmp_path / "kohaku.yaml").write_text(text)
    entries = workspace_manifest_entries(SimpleNamespace(root_path=tmp_path), "tools")
    assert [entry["name"] for entry in entries] == names


@pytest.mark.parametrize(
    "entry, kind",
    [
        ({"name": "stdin_input"}, "input"),
        ({"name": "stdout_output"}, "output"),
        ({"class": "MyInput"}, "input"),
        ({"class_name": "MyOutput"}, "output"),
        ({"name": "weird"}, "unknown"),
    ],
)
def test_an_entry_says_which_way_it_goes(entry, kind):
    assert classify_io(entry) == kind
