"""What a call in a reply carries. How a reply is cut apart is in ``test_every_cut.py``."""

import pytest

from kohakuterrarium.parsing import (
    BRACKET_FORMAT,
    XML_FORMAT,
    ParserConfig,
    StreamParser,
    TextEvent,
    ToolCallEvent,
    parse_full,
)
from kohakuterrarium.parsing.format import ToolCallFormat

COLONS = ToolCallFormat(arg_prefix="!!", arg_kv_sep=":")


def _parse(text, fmt=BRACKET_FORMAT, **settings):
    tools = {"send_channel", "python", "bash", "read"}
    return parse_full(
        text,
        ParserConfig(
            tool_format=fmt, known_tools=tools, known_commands={"info"}, **settings
        ),
    )


@pytest.mark.parametrize(
    "name, block, args",
    [
        (
            "send_channel",
            "@@channel=team\n@@message=Two rooms:\n- one\n\n  - two",
            {"channel": "team", "message": "Two rooms:\n- one\n\n  - two"},
        ),
        (
            "send_channel",
            "@@message=Hello,\n@@channel=team\n\nthe ferry leaves at 9",
            {"channel": "team", "message": "Hello,\n\nthe ferry leaves at 9"},
        ),
        ("python", "@@code=if a:\n    b()", {"code": "if a:\n    b()"}),
        ("bash", "@@command=\nls", {"command": "ls"}),
        ("bash", "@@flag\nls", {"flag": "", "command": "ls"}),
        ("bash", "", {}),
        ("agent", "@@task=Look at\nboth", {"task": "Look at\nboth"}),
        ("read", "@@path=a.py\nLet me see.", {"path": "a.py"}),
    ],
)
def test_the_lines_after_a_text_argument_belong_to_it(name, block, args):
    [call] = _parse(f"[/{name}]\n{block}\n[{name}/]")
    assert (call.name, call.args) == (name, args)


def test_a_command_without_text_and_a_format_of_ones_own():
    [command] = _parse("[/info][info/]")
    assert (command.command, command.args) == ("info", "")
    [call] = _parse("[/bash]\n!!command:ls\n[bash/]", COLONS)
    assert call.args == {"command": "ls"}


@pytest.mark.parametrize(
    "text, fmt, raw",
    [
        ("[/read]\n@@path=x\nbody\n[read/]", BRACKET_FORMAT, None),
        ('<bash arg="v">code</bash>', XML_FORMAT, None),
        ('<read path="x"/>', XML_FORMAT, None),
        ("[/bash]ls[bash/]", BRACKET_FORMAT, "[/bash]\nls\n[bash/]"),
    ],
)
def test_the_call_as_it_was_written(text, fmt, raw):
    (call,) = _parse(text, fmt)
    assert call.raw == (raw or text)


@pytest.mark.parametrize("size", [1, 7, 500])
@pytest.mark.parametrize(
    "written, args",
    [
        ('<bash command="a > b"/>', {"command": "a > b"}),
        ("<bash command='say \"hi\"'/>", {"command": 'say "hi"'}),
        ('<bash command="ls /"/>', {"command": "ls /"}),
        (
            '<bash cwd="a/b">x && y</bash>',
            {"cwd": "a/b", "command": "x && y"},
        ),
        (
            '<bash command="a &lt; b &amp;&amp; say &quot;c&quot;"/>',
            {"command": 'a < b && say "c"'},
        ),
    ],
)
def test_xml_attributes_hold_what_xml_allows(written, args, size):
    # Fault: the tag ended at the first ">" or "/" inside a quoted value.
    parser = StreamParser(ParserConfig(tool_format=XML_FORMAT, known_tools={"bash"}))
    text = f"Look. {written} Done."
    pieces = [text[i : i + size] for i in range(0, len(text), size)]
    events = [e for piece in pieces for e in parser.feed(piece)] + parser.flush()
    assert [e.args for e in events if isinstance(e, ToolCallEvent)] == [args]
    said = "".join(e.text for e in events if isinstance(e, TextEvent))
    assert said == "Look.  Done."
