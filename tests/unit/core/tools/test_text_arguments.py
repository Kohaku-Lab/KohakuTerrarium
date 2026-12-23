"""List and object arguments of text-format calls."""

import html
import json

import pytest

from kohakuterrarium.builtins.tools.app.show import ShowAppTool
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
    @pytest.mark.parametrize("indent", [None, 2])
    def test_patch_of_show_app_arrives_as_a_list(self, indent):
        patch = json.dumps(EDITS, indent=indent)
        call = _call(
            f"[/show_app]@@update=w1\n@@patch={patch}\n[show_app/]", ShowAppTool()
        )
        assert call.args == {"update": "w1", "patch": EDITS}

    def test_an_xml_attribute_carries_json_with_entities(self):
        patch = html.escape(json.dumps(EDITS))
        call = _call(
            f'<show_app update="w1" patch="{patch}"></show_app>',
            ShowAppTool(),
            XML_FORMAT,
        )
        assert call.args == {"update": "w1", "patch": EDITS}

    def test_edits_of_multi_edit_arrive_as_a_list(self):
        edits = [{"old": "x", "new": "y"}]
        call = _call(
            f"[/multi_edit]@@path=a.py\n@@edits={json.dumps(edits)}\n[multi_edit/]",
            MultiEditTool(),
        )
        assert call.args == {"path": "a.py", "edits": edits}

    def test_without_a_registry_the_call_is_unchanged(self):
        call = ToolCallEvent(name="show_app", args={"patch": "[]"})
        assert decode_tool_call(call, None) is call


class TestDecodeTextArguments:
    SCHEMA = {
        "properties": {
            "rows": {"type": "array"},
            "spec": {"anyOf": [{"type": "object"}, {"type": "null"}]},
            "either": {"type": ["array", "string"]},
            "text": {"type": "string"},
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
        ],
    )
    def test_other_text_is_left_for_the_tool(self, args):
        assert decode_text_arguments(args, self.SCHEMA) == args

    def test_values_of_the_wanted_type_are_read_and_the_given_args_kept(self):
        args = {"rows": " [1, 2] ", "spec": "{}", "text": "[1]"}
        decoded = decode_text_arguments(args, self.SCHEMA)
        assert decoded == {"rows": [1, 2], "spec": {}, "text": "[1]"}
        assert args["rows"] == " [1, 2] "

    def test_the_body_of_a_tool_that_takes_one_is_not_read_as_json(self):
        schema = {"properties": {"rows": {"type": "array"}, "content": {}}}
        args = {"rows": "[1,", "content": "2]"}
        assert decode_text_arguments(args, schema) == args

    def test_a_native_value_stays(self):
        assert decode_text_arguments({"rows": [1]}, self.SCHEMA) == {"rows": [1]}
