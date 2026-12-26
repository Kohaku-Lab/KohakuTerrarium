"""Which rows of the kept state another machine gets with a copy of the session."""

import pytest

from kohakuterrarium.session.store.records.state_rows import belongs_to_copy


@pytest.mark.parametrize(
    ("key", "goes"),
    [
        ("alice:scratchpad", True),
        ("alice:notes", True),
        ("alice:triggers", True),
        ("alice:turn_count", True),
        ("alice:of a later version", True),
        ("counters:max_event_id", False),
        ("counters:exact_event_id", False),
        ("left_event:1766000000.000000:0a1b", False),
        ("resume:clean_checkpoint", False),
        ("embedding_config", False),
        ("summary:turns", False),
        ("alice:snapshot_event_id", False),
        ("alice:snapshot_branch", False),
        ("alice:branch_snapshots", False),
        ("alice:branch_view", False),
        ("alice:noted_damage", False),
        ("alice:open_text", False),
        ("alice:open_text:3", False),
        ("alice:model_selection", False),
        ("alice:llm_profile", False),
        ("alice:plugin_selection", False),
        ("alice:plugins_known", False),
        ("alice:disabled_tools", False),
        ("alice:prompt_edits", False),
        ("alice:native_tool_options", False),
        ("alice:tool_options", False),
        ("alice:plugin_options", False),
    ],
)
def test_a_copy_gets_every_row_but_those_of_one_file(key, goes):
    """A number or a checkpoint of another file would name events this one lacks."""
    assert belongs_to_copy(key) is goes
