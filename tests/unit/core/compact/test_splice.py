"""Where a conversation is cut for a compaction, and the summary in its place."""

import pytest

from kohakuterrarium.core.compact.splice import (
    splice_conversation,
)
from kohakuterrarium.core.conversation.conversation import Conversation


def _conversation(turns=6):
    conv = Conversation()
    conv.append("system", "sys")
    for index in range(turns):
        conv.append("user", f"u{index}")
        conv.append("assistant", f"a{index}")
    return conv


def _call(name):
    function = {"name": "bash", "arguments": "{}"}
    return {"id": name, "type": "function", "function": function}


def test_a_cut_on_a_tool_result_is_refused():
    # Moving the cut back would keep what the summary already tells.
    conv = _conversation(turns=2)
    conv.append("assistant", "", tool_calls=[_call("tc")])
    conv.append("tool", "done", tool_call_id="tc")
    before = conv.get_messages()
    assert splice_conversation(conv, len(before) - 1, "S", 1) is False
    assert conv.get_messages() == before


@pytest.mark.parametrize("answered", [[], ["one"]])
def test_calls_that_still_run_stay_announced(answered):
    conv = _conversation()
    conv.append("assistant", "", tool_calls=[_call("one"), _call("two")])
    for name in answered:
        conv.append("tool", "result", tool_call_id=name)
    assert splice_conversation(conv, 5, "S", 1)
    announced = conv.get_messages()[-1 - len(answered)]
    assert [call["id"] for call in announced.tool_calls] == ["one", "two"]
