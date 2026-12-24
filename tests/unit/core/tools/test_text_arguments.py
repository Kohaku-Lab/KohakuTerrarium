"""Arguments of text-format calls that are not text."""

import html
import json

import pytest

from kohakuterrarium.builtins.tools.canvas.tool import CanvasTool
from kohakuterrarium.builtins.tools.files.multi_edit import MultiEditTool
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.tools.text_arguments import (
    decode_text_arguments,
    decode_tool_call,
)
from kohakuterrarium.parsing import (
    BRACKET_FORMAT,
    XML_FORMAT,
    ParserConfig,
    StreamParser,
    ToolCallEvent,
)

EDITS = [{"find": "a [b] c", "replace": '<p class="x">'}]


def _call(text, tool, tool_format=BRACKET_FORMAT):
    """The call a creature would start for ``text``."""
    registry = Registry()
    registry.register_tool(tool)
    parser = StreamParser(
        ParserConfig(known_tools={tool.tool_name}, tool_format=tool_format)
    )
    events = [*parser.feed(text), *parser.flush()]
    (call,) = [event for event in events if isinstance(event, ToolCallEvent)]
    return decode_tool_call(call, registry)


class TestDecodeToolCall:
    def test_edits_of_canvas_arrive_as_a_list(self):
        edits = json.dumps(EDITS)
        call = _call(f"[/canvas]@@pearl=w1\n@@edits={edits}\n[canvas/]", CanvasTool())
        assert call.args == {"pearl": "w1", "edits": EDITS}

    def test_an_xml_attribute_carries_json_with_entities(self):
        edits = html.escape(json.dumps(EDITS))
        call = _call(
            f'<canvas pearl="w1" edits="{edits}"></canvas>',
            CanvasTool(),
            XML_FORMAT,
        )
        assert call.args == {"pearl": "w1", "edits": EDITS}

    def test_edits_of_multi_edit_arrive_as_a_list(self):
        edits = [{"old": "x", "new": "y"}]
        call = _call(
            f"[/multi_edit]@@path=a.py\n@@edits={json.dumps(edits)}\n[multi_edit/]",
            MultiEditTool(),
        )
        assert call.args == {"path": "a.py", "edits": edits}

    def test_without_a_registry_the_call_is_unchanged(self):
        call = ToolCallEvent(name="canvas", args={"edits": "[]"})
        assert decode_tool_call(call, None) is call


class TestDecodeTextArguments:
    SCHEMA = {
        "properties": {
            "rows": {"type": "array"},
            "spec": {"anyOf": [{"type": "object"}, {"type": "null"}]},
            "either": {"type": ["array", "string"]},
            "text": {"type": "string"},
            "count": {"type": "integer"},
            "ratio": {"type": "number"},
            "on": {"type": "boolean"},
            "loose": {},
        }
    }

    @pytest.mark.parametrize(
        "args",
        [
            {"rows": "one, two"},
            {"rows": '{"a": 1}'},
            {"rows": "[1, 2"},
            {"either": "[1]"},
            {"text": "[1]"},
            {"loose": "[1]"},
            {"unknown": "[1]"},
            {"rows": "[1", "content": "and prose"},
            {"count": "a few"},
            {"count": "1.5"},
            {"count": "true"},
            {"on": "1"},
        ],
    )
    def test_other_text_is_left_for_the_tool(self, args):
        assert decode_text_arguments(args, self.SCHEMA) == args

    def test_values_of_the_wanted_type_are_read_and_the_given_args_kept(self):
        args = {"rows": " [1, 2] ", "spec": "{}", "text": "[1]"}
        args |= {"count": "3", "ratio": "0.5", "on": "False"}
        decoded = decode_text_arguments(args, self.SCHEMA)
        assert decoded.pop("on") is False
        assert decoded == {
            "rows": [1, 2],
            "spec": {},
            "text": "[1]",
            "count": 3,
            "ratio": 0.5,
        }
        assert args["rows"] == " [1, 2] "

    def test_the_body_of_a_tool_that_takes_one_is_not_read_as_json(self):
        schema = {"properties": {"rows": {"type": "array"}, "content": {}}}
        args = {"rows": "[1,", "content": "2]"}
        assert decode_text_arguments(args, schema) == args

    def test_a_native_value_stays(self):
        assert decode_text_arguments({"rows": [1]}, self.SCHEMA) == {"rows": [1]}
