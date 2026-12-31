"""Which rows of the kept state another machine gets with a copy of the session."""

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.state_rows import (
    TAKEN_IN_KEY,
    belongs_to_copy,
    rows_for_copy,
)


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


@pytest.mark.parametrize("named", [None, [TAKEN_IN_KEY, "mail:alice", "typed:alice"]])
def test_a_copy_has_a_message_before_it_knows_that_it_came(tmp_path, named):
    """Fault: the line breaks between the two, the session goes on from the copy, and the
    message that is sent again counts as one it has."""
    store = SessionStore(tmp_path / "one.kohakutr")
    for key in (TAKEN_IN_KEY, "mail:alice", "typed:alice"):
        store.state[key] = ["msg_1"]
    assert list(rows_for_copy(store, named))[-1] == TAKEN_IN_KEY
    store.close(update_status=False)
