"""How an example call is written, and what the text of a call becomes."""

import pytest

from kohakuterrarium.parsing import BRACKET_FORMAT, XML_FORMAT
from kohakuterrarium.parsing.format import ToolCallFormat, format_tool_call_example
from kohakuterrarium.parsing.patterns import build_tool_args, parse_attributes

INLINE = ToolCallFormat(arg_style="inline")
LINES = ToolCallFormat("<", ">", False, "line", "@@", ":")


@pytest.mark.parametrize(
    "fmt, args, body, written",
    [
        (BRACKET_FORMAT, None, "", "[/tool]\n[tool/]"),
        (
            BRACKET_FORMAT,
            {"k": "v", "x": "1"},
            "hello",
            "[/tool]\n@@k=v\n@@x=1\nhello\n[tool/]",
        ),
        (XML_FORMAT, None, "", "<tool>\n</tool>"),
        (XML_FORMAT, {"a": "1", "b": "2"}, "hi", '<tool a="1" b="2">\nhi\n</tool>'),
        (INLINE, {"k": "v"}, "", '[/tool k="v"]\n[tool/]'),
        (LINES, {"k": "v"}, "", "<tool>\n@@k:v\n</tool>"),
    ],
)
def test_an_example_is_written_in_the_format(fmt, args, body, written):
    assert format_tool_call_example(fmt, "tool", args=args, body=body) == written


@pytest.mark.parametrize(
    "tool, given, body, args",
    [
        ("python", {}, "print()", {"code": "print()"}),
        ("edit", {"path": "x"}, "diff", {"path": "x", "diff": "diff"}),
        ("bash", {}, "   ls  \n  ", {"command": "ls"}),
        ("bash", {"command": "given"}, "", {"command": "given"}),
        ("bash", {"command": "given"}, "body", {"command": "given"}),
    ],
)
def test_the_body_is_the_main_argument_unless_that_was_given(tool, given, body, args):
    assert build_tool_args(tool, given, body) == args


def test_the_body_goes_to_the_argument_of_an_own_map():
    own = {"toot": "noise"}
    assert build_tool_args("toot", {}, "honk", content_arg_map=own) == {"noise": "honk"}
    assert build_tool_args("bash", {}, "ls", content_arg_map=own) == {"content": "ls"}


@pytest.mark.parametrize(
    "text, attributes",
    [
        ("", {}),
        ("not an attribute", {}),
        (' k  =  "two words" n="1"', {"k": "two words", "n": "1"}),
    ],
)
def test_attributes(text, attributes):
    assert parse_attributes(text) == attributes
