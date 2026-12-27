"""Unit tests for :mod:`kohakuterrarium.core.compact.arguments`."""

import json

import pytest

from kohakuterrarium.core.compact.arguments import compact_tool_arguments
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult


class _Shrinking(BaseTool):
    @property
    def tool_name(self):
        return "shrink"

    @property
    def description(self):
        return "shrinks"

    async def _execute(self, args, **kwargs):
        return ToolResult(output="ok")

    def compact_arguments(self, args):
        if args.get("body") == "short":
            return None
        return {**args, "body": "short"}


class _Plain(_Shrinking):
    @property
    def tool_name(self):
        return "plain"

    def compact_arguments(self, args):
        return BaseTool.compact_arguments(self, args)


def _call(call_id, name, args):
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(args)},
    }


def _conversation(tail_tool: bool):
    conv = Conversation()
    conv.append("system", "sys")
    conv.append("user", "go")
    conv.append(
        "assistant",
        "",
        tool_calls=[
            _call("c1", "shrink", {"body": "x" * 500}),
            _call("c2", "plain", {"body": "y" * 500}),
            _call("c3", "missing", {"body": "z"}),
        ],
    )
    conv.append("tool", "done", tool_call_id="c1")
    conv.append("tool", "done", tool_call_id="c2")
    conv.append("tool", "done", tool_call_id="c3")
    conv.append("assistant", "", tool_calls=[_call("c4", "shrink", {"body": "new"})])
    conv.append("tool", "done", tool_call_id="c4")
    if not tail_tool:
        conv.append("assistant", "answer")
    return conv


def _args(conv, call_id):
    for msg in conv.get_messages():
        for call in getattr(msg, "tool_calls", None) or []:
            if call["id"] == call_id:
                return json.loads(call["function"]["arguments"])
    raise KeyError(call_id)


def _registry():
    reg = Registry()
    reg.register_tool(_Shrinking())
    reg.register_tool(_Plain())
    return reg


@pytest.mark.parametrize("tail_tool", [True, False])
def test_old_calls_shrink_and_those_the_model_has_yet_to_answer_stay(tail_tool):
    conv = _conversation(tail_tool)
    compact_tool_arguments(conv, _registry())
    assert _args(conv, "c1") == {"body": "short"}
    assert _args(conv, "c2") == {"body": "y" * 500}, "default hook keeps arguments"
    assert _args(conv, "c3") == {"body": "z"}, "of a tool that is not there"
    assert _args(conv, "c4") == {"body": "new" if tail_tool else "short"}
    assert compact_tool_arguments(conv, _registry()) == 0, "idempotent"
