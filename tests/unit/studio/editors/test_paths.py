"""Names and paths that a page sends stay inside the folder they belong to."""

import pytest

from kohakuterrarium.studio.editors.utils_paths import (
    UnsafePath,
    ensure_in_root,
    sanitize_name,
)


@pytest.mark.parametrize("name", ["my_tool", "SomeCreature"])
def test_a_plain_name_is_taken_as_it_is(name):
    assert sanitize_name(name) == name


@pytest.mark.parametrize(
    "name",
    ["", None, "  my_tool", "my_tool  ", ".hidden"]
    + ["sub/path", "sub\\path", "../escape", "a/../b"]
    + ["CON", "con", "prn", "AUX", "nul", "com1", "lpt9"],
)
def test_a_name_that_leads_elsewhere_or_that_windows_keeps_is_refused(name):
    with pytest.raises(ValueError):
        sanitize_name(name)


def test_a_path_stays_below_its_root(tmp_path):
    inside = (tmp_path / "prompts" / "system.md").resolve()
    assert ensure_in_root(tmp_path, "prompts/system.md") == inside
    for path in ("../escape", "a/../../escape", str(tmp_path / "x.txt"), ""):
        with pytest.raises(UnsafePath):
            ensure_in_root(tmp_path, path)
