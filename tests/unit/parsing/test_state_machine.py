"""Unit tests for :mod:`kohakuterrarium.parsing.state_machine`.

The StreamParser is the most important parser in the framework: it
extracts tool calls, sub-agent calls, framework commands, and output
blocks from streaming LLM tokens.  A bug here drops tool calls
silently — the model thinks it called a tool, the controller never
runs it, and the user sees a stuck conversation.

How a reply is taken apart whatever its chunks are, incomplete and misleading
markers included, is in ``test_every_cut.py``; here is what a call carries.
"""

import pytest

from kohakuterrarium.parsing.events import (
    CommandEvent,
    OutputCallEvent,
    SubAgentCallEvent,
    TextEvent,
    ToolCallEvent,
)
from kohakuterrarium.parsing.format import BRACKET_FORMAT, XML_FORMAT, ToolCallFormat
from kohakuterrarium.parsing.patterns import ParserConfig
from kohakuterrarium.parsing.state_machine import (
    ParserState,
    StreamParser,
    parse_full,
)

# ── helpers ──────────────────────────────────────────────────────────


def _cfg(*, fmt: ToolCallFormat = BRACKET_FORMAT, **kw) -> ParserConfig:
    """Build a ParserConfig with the tool/subagent/command sets the test needs."""
    c = ParserConfig(
        tool_format=fmt,
        known_tools=kw.pop("known_tools", set()),
        known_subagents=kw.pop("known_subagents", {"agent"}),
        known_commands=kw.pop("known_commands", {"info", "read_job"}),
        known_outputs=kw.pop("known_outputs", set()),
    )
    for k, v in kw.items():
        setattr(c, k, v)
    return c


def _events(text: str, cfg: ParserConfig | None = None) -> list:
    return parse_full(text, cfg or _cfg(known_tools={"bash", "edit", "write"}))


# ── bracket format ───────────────────────────────────────────────────


class TestBracketTool:
    def test_simple_tool_call(self):
        ev = _events("before [/bash]ls -la[bash/] after", _cfg(known_tools={"bash"}))
        # Three events: text-before, tool, text-after.
        types = [type(e).__name__ for e in ev]
        assert types == ["TextEvent", "ToolCallEvent", "TextEvent"]
        tool = ev[1]
        assert tool.name == "bash"
        assert tool.args == {"command": "ls -la"}
        # Raw is the original-ish form: opener + body + closer.  The
        # body lands as ``command`` via the content_arg_map at
        # event-emit time, but ``_build_raw`` uses the BRACKET-parsed
        # args (no @@command= line) + the body so the raw matches what
        # the model actually emitted.
        assert tool.raw == "[/bash]\nls -la\n[bash/]"

    def test_multiline_tool_with_args(self):
        text = "[/write]\n@@path=x.py\nbody line 1\nbody line 2\n[write/]"
        ev = _events(text, _cfg(known_tools={"write"}))
        tools = [e for e in ev if isinstance(e, ToolCallEvent)]
        assert len(tools) == 1
        assert tools[0].name == "write"
        # ``write`` uses ``content`` as the body arg in the default map.
        assert tools[0].args == {"path": "x.py", "content": "body line 1\nbody line 2"}

    def test_block_with_no_body_no_args(self):
        ev = _events("[/bash][bash/]", _cfg(known_tools={"bash"}))
        tools = [e for e in ev if isinstance(e, ToolCallEvent)]
        assert len(tools) == 1
        assert tools[0].args == {}

    @pytest.mark.parametrize(
        ("name", "block", "args"),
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
            ("agent", "@@task=Look at\nboth", {"task": "Look at\nboth"}),
            ("read", "@@path=a.py\nLet me see.", {"path": "a.py"}),
        ],
        ids=["last", "not-last", "indented", "empty", "sub-agent", "one-line"],
    )
    def test_the_lines_after_a_text_argument_belong_to_it(self, name, block, args):
        tools = {"send_channel", "python", "bash", "read"}
        [call] = _events(f"[/{name}]\n{block}\n[{name}/]", _cfg(known_tools=tools))
        assert call.args == args

    def test_arg_without_value(self):
        ev = _events("[/bash]\n@@flag\nls\n[bash/]", _cfg(known_tools={"bash"}))
        tool = next(e for e in ev if isinstance(e, ToolCallEvent))
        assert tool.args == {"flag": "", "command": "ls"}


class TestBracketSubAgent:
    def test_subagent_call_default_tag(self):
        ev = _events(
            "[/agent]explore this[agent/]",
            _cfg(known_subagents={"agent"}),
        )
        sa = next(e for e in ev if isinstance(e, SubAgentCallEvent))
        assert sa.name == "agent"
        assert sa.args == {"task": "explore this"}

    def test_subagent_inline_args_preserved(self):
        ev = _events(
            "[/agent]\n@@type=planner\ndo the thing\n[agent/]",
            _cfg(known_subagents={"agent"}),
        )
        sa = next(e for e in ev if isinstance(e, SubAgentCallEvent))
        assert sa.name == "agent"
        assert sa.args["type"] == "planner"
        assert sa.args["task"] == "do the thing"


class TestBracketCommand:
    def test_command_default(self):
        ev = _events("[/info]bash[info/]", _cfg(known_commands={"info"}))
        cmd = next(e for e in ev if isinstance(e, CommandEvent))
        assert cmd.command == "info"
        assert cmd.args == "bash"

    def test_command_with_no_body(self):
        ev = _events("[/info][info/]", _cfg(known_commands={"info"}))
        cmd = next(e for e in ev if isinstance(e, CommandEvent))
        assert cmd.args == ""


class TestBracketOutput:
    def test_explicit_output_block(self):
        ev = _events(
            "[/output_discord]hello world[output_discord/]",
            _cfg(known_outputs={"discord"}),
        )
        out = next(e for e in ev if isinstance(e, OutputCallEvent))
        assert out.target == "discord"
        assert out.content == "hello world"


# ── XML format ───────────────────────────────────────────────────────


class TestXmlTool:
    def test_xml_tool_call(self):
        ev = _events("<bash>ls</bash>", _cfg(fmt=XML_FORMAT, known_tools={"bash"}))
        tool = next(e for e in ev if isinstance(e, ToolCallEvent))
        assert tool.name == "bash"
        # XML mode: body becomes the ``content`` (default) or mapped arg.
        assert tool.args == {"command": "ls"}

    def test_xml_with_inline_attrs(self):
        ev = _events(
            '<edit path="x.py">diff body</edit>',
            _cfg(fmt=XML_FORMAT, known_tools={"edit"}),
        )
        tool = next(e for e in ev if isinstance(e, ToolCallEvent))
        assert tool.name == "edit"
        assert tool.args == {"path": "x.py", "diff": "diff body"}

    def test_xml_self_closing(self):
        ev = _events(
            '<read path="x.py"/>',
            _cfg(fmt=XML_FORMAT, known_tools={"read"}),
        )
        tool = next(e for e in ev if isinstance(e, ToolCallEvent))
        assert tool.name == "read"
        assert tool.args == {"path": "x.py"}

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
    def test_xml_attributes_hold_what_xml_allows(self, written, args, size):
        # Fault: the tag ended at the first ">" or "/" inside a quoted value.
        parser = StreamParser(_cfg(fmt=XML_FORMAT, known_tools={"bash"}))
        text = f"Look. {written} Done."
        pieces = [text[i : i + size] for i in range(0, len(text), size)]
        events = [e for piece in pieces for e in parser.feed(piece)] + parser.flush()
        assert [e.args for e in events if isinstance(e, ToolCallEvent)] == [args]
        said = "".join(e.text for e in events if isinstance(e, TextEvent))
        assert said == "Look.  Done."


# ── parse_full convenience ───────────────────────────────────────────


class TestParseFull:
    def test_runs_flush(self):
        # parse_full ensures flush is called — incomplete blocks should
        # surface as text.
        out = parse_full("[/bash]ls", _cfg(known_tools={"bash"}))
        text = "".join(e.text for e in out if isinstance(e, TextEvent))
        assert "[/bash]" in text
        assert "ls" in text

    def test_with_default_config(self):
        out = parse_full("plain text")
        assert len(out) == 1
        assert isinstance(out[0], TextEvent)
        assert out[0].text == "plain text"


# ── reset and state inspection ───────────────────────────────────────


class TestParserState:
    def test_initial_state_is_normal(self):
        p = StreamParser()
        assert p.state == ParserState.NORMAL

    def test_state_resets_after_complete_block(self):
        p = StreamParser(_cfg(known_tools={"bash"}))
        p.feed("[/bash]ls[bash/]")
        assert p.state == ParserState.NORMAL
        assert p.current_name == ""
        assert p.block_buffer == ""

    def test_flush_resets_state(self):
        p = StreamParser(_cfg(known_tools={"bash"}))
        p.feed("[/bash]ls")  # incomplete
        p.flush()
        assert p.state == ParserState.NORMAL


# ── raw rebuilding ───────────────────────────────────────────────────


class TestRawReconstruction:
    def test_bracket_raw_round_trip(self):
        ev = _events(
            "[/write]\n@@path=x.py\nbody\n[write/]",
            _cfg(known_tools={"write"}),
        )
        tool = next(e for e in ev if isinstance(e, ToolCallEvent))
        # Raw rebuilds the canonical form.
        assert "[/write]" in tool.raw
        assert "path=x.py" in tool.raw
        assert "body" in tool.raw
        assert "[write/]" in tool.raw

    def test_xml_raw_round_trip(self):
        ev = _events(
            '<bash arg="v">code</bash>',
            _cfg(fmt=XML_FORMAT, known_tools={"bash"}),
        )
        tool = next(e for e in ev if isinstance(e, ToolCallEvent))
        # XML raw: <bash arg="v">code</bash> — but the args dict gets the
        # body merged into ``command`` (the bash content arg), so the
        # rebuild includes that.
        assert "<bash" in tool.raw
        assert "</bash>" in tool.raw

    def test_xml_self_closing_raw(self):
        ev = _events(
            '<read path="x"/>',
            _cfg(fmt=XML_FORMAT, known_tools={"read"}),
        )
        tool = next(e for e in ev if isinstance(e, ToolCallEvent))
        # No body → self-closing raw form.
        assert tool.raw.endswith("/>")


# ── arg-style: line with custom separators ───────────────────────────


class TestCustomArgFormat:
    def test_colon_separator(self):
        fmt = ToolCallFormat(arg_prefix="!!", arg_kv_sep=":", arg_style="line")
        ev = _events(
            "[/bash]\n!!command:ls\n[bash/]",
            _cfg(fmt=fmt, known_tools={"bash"}),
        )
        tool = next(e for e in ev if isinstance(e, ToolCallEvent))
        assert tool.args == {"command": "ls"}


# ── multi-block sequencing ───────────────────────────────────────────


class TestMultipleBlocks:
    def test_two_tools_back_to_back(self):
        ev = _events("[/bash]a[bash/][/bash]b[bash/]", _cfg(known_tools={"bash"}))
        tools = [e for e in ev if isinstance(e, ToolCallEvent)]
        assert len(tools) == 2
        assert tools[0].args["command"] == "a"
        assert tools[1].args["command"] == "b"

    def test_mixed_tool_command_subagent(self):
        ev = _events(
            "[/bash]ls[bash/]" "[/info]bash[info/]" "[/agent]explore[agent/]",
            _cfg(
                known_tools={"bash"},
                known_commands={"info"},
                known_subagents={"agent"},
            ),
        )
        kinds = [type(e).__name__ for e in ev if not isinstance(e, TextEvent)]
        assert kinds == ["ToolCallEvent", "CommandEvent", "SubAgentCallEvent"]
