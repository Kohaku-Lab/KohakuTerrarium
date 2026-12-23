"""Replies cut at every position: the same calls and the same text whatever the chunks
are, and plain text goes out as soon as it cannot be the beginning of a call any more.
"""

import pytest

from kohakuterrarium.parsing.events import (
    CommandEvent,
    OutputCallEvent,
    SubAgentCallEvent,
    TextEvent,
    ToolCallEvent,
)
from kohakuterrarium.parsing.format import BRACKET_FORMAT, XML_FORMAT
from kohakuterrarium.parsing.patterns import ParserConfig
from kohakuterrarium.parsing.state_machine import StreamParser

NAMES = (
    "bash",
    "edit",
    "read",
    "link",
    "agent",
    "info",
    "output_tts",
    "send_channel",
)

LS = {"command": "ls"}
BASH = ("[/bash]ls[bash/]", ("tool", "bash", LS))
X_BASH = ("<bash>ls</bash>", ("tool", "bash", LS))

# a reply in its parts: plain text, or a call as it is written and what it asks for
BRACKET = {
    "text": ["one moment \n\n please, 等一下 "],
    "calls": [
        "first ",
        BASH,
        BASH,
        "\n",
        ("[/info]bash[info/]", ("command", "info", "bash")),
        ("[/agent]\n@@type=plan\ngo\n[agent/]", ("agent", {"type": "plan", "task": "go"})),
        (
            "[/send_channel]\n@@channel=plan\ntwo\nlines\n[send_channel/]",
            ("tool", "send_channel", {"channel": "plan", "message": "two\nlines"}),
        ),
        ("[/output_tts]hello[output_tts/]", ("output", "tts", "hello")),
        " last",
    ],
    "no-markers": ["a[0] [x](y) [/ ] [/1nope [/bash! [/bas and [bash/] or [/bashful]."],
    "unknown-block": ["see\n [/ghost]\n [/bash]ls[bash/] x[ghost/] then ", BASH, " end"],
    "unknown-at-once": ["[/ghost][/bash]ls[bash/][ghost/]", BASH],
    "unknown-in-line": ["see [/ghost] and [/ba] ", BASH, " [ghost/] [/output_x]hi ", BASH],
    "unknown-open": ["see\n[/ghost] and on [/output_x]hi[output_x/] it goes"],
    "never-ends": ["[/br]\n", BASH, "\n[/hr]", BASH],
    "right-after": ["[", BASH, "] [/bash", BASH, " [/", BASH],
    "traps-inside": [
        (
            "[/bash]ls [bash] [/edit] [no/] [bash! [bash/x [[bash/]",
            ("tool", "bash", {"command": "ls [bash] [/edit] [no/] [bash! [bash/x ["}),
        ),
        " done",
    ],
    "ends-in-bracket": ["so ["],
    "ends-in-slash": ["so [/"],
    "ends-in-name": ["so [/bas"],
    "ends-in-block": ["so [/bash]\n@@a=1\nls [no/] "],
    "ends-in-close": ["so [/bash]ls[bash/"],
}  # fmt: skip

XML = {
    "calls": [
        "first ",
        X_BASH,
        ('<read path="a/b.py"/>', ("tool", "read", {"path": "a/b.py"})),
        (
            '<edit path="a.py">x <b>y</b> </no> <<z</edit>',
            ("tool", "edit", {"path": "a.py", "diff": "x <b>y</b> </no> <<z"}),
        ),
        " last",
    ],
    "no-markers": ["a < b, <1> </bash> <bash! and <ba or 1<中文, <- <bashful."],
    "html": ['<div class="a/b">\n<bash>ls</bash> <br/></div> ', X_BASH, " end"],
    "example": ["So:\n\t<example>\n<bash>ls</bash>\n</example>\n", X_BASH],
    "word-in-line": [
        "a List<String> or Map<ba, V>, <b>bold</b> and <a href='x'>it</a>: ",
        X_BASH,
        " <bas> ",
        X_BASH,
    ],
    "never-ends": [
        "<br>\n",
        X_BASH,
        '\n  <img src="a/b.png" alt="x">\n<IMG src=c>',
        X_BASH,
        '\n<input type="text" />\n<hr>\n<re>\n<br>\n<bash>ls</bash>\n</re>\n<area>',
        X_BASH,
    ],
    "never-ends-but-a-tool": [
        ("<link>a <br> b</link>", ("tool", "link", {"content": "a <br> b"})),
        "\n<base>",
        X_BASH,
    ],
    "smaller-than": ["if x <y and ", X_BASH, " or <br /> ", X_BASH],
    "after-a-call": [X_BASH, "<div>", X_BASH, "\n", X_BASH, " <div>", X_BASH, "</div>"],
    "right-after": ["<", X_BASH, "> <bash", X_BASH],
    "ends-in-name": ["so <rea"],
    "ends-in-attribute": ['so <read path="x/y'],
    "ends-in-slash": ['so <read path="x"/'],
    "ends-in-close": ["so <bash>ls</bas"],
}

CASES = [
    pytest.param(fmt, parts, id=f"{kind}-{name}")
    for kind, fmt, table in (
        ("bracket", BRACKET_FORMAT, BRACKET),
        ("xml", XML_FORMAT, XML),
    )
    for name, parts in table.items()
]


def _parser(fmt) -> StreamParser:
    return StreamParser(
        ParserConfig(
            tool_format=fmt,
            known_tools={"bash", "edit", "read", "link", "send_channel"},
            known_commands={"info"},
            known_outputs={"tts"},
        )
    )


def _merged(items: list) -> list:
    out: list = []
    for item in items:
        if item[0] == "text" and out and out[-1][0] == "text":
            item = ("text", out.pop()[1] + item[1])
        out.append(item)
    return out


def _seen(events: list) -> list:
    out = []
    for event in events:
        match event:
            case TextEvent(text=text):
                out.append(("text", text))
            case ToolCallEvent(name=name, args=args):
                out.append(("tool", name, args))
            case SubAgentCallEvent(args=args):
                out.append(("agent", args))
            case CommandEvent(command=name, args=args):
                out.append(("command", name, args))
            case OutputCallEvent(target=target, content=content):
                out.append(("output", target, content))
    return _merged(out)


def _parts(parts: list) -> tuple[str, list, list[str]]:
    """The reply, what it should give, and the plain text in it up to each character."""
    reply, plain, upto = "", "", [""]
    for part in parts:
        raw = part if isinstance(part, str) else part[0]
        for char in raw:
            plain += char if isinstance(part, str) else ""
            upto.append(plain)
        reply += raw
    wanted = [("text", part) if isinstance(part, str) else part[1] for part in parts]
    return reply, _merged(wanted), upto


@pytest.mark.parametrize("fmt, parts", CASES)
def test_the_same_whatever_the_chunks_are(fmt, parts):
    reply, wanted, _ = _parts(parts)
    for cut in range(len(reply) + 1):
        parser = _parser(fmt)
        events = parser.feed(reply[:cut]) + parser.feed(reply[cut:]) + parser.flush()
        assert _seen(events) == wanted, (reply[:cut], reply[cut:])
    parser = _parser(fmt)
    events = [event for char in reply for event in parser.feed(char)]
    assert _seen(events + parser.flush()) == wanted


@pytest.mark.parametrize("fmt, parts", CASES)
def test_only_what_may_become_a_call_is_held(fmt, parts):
    reply, _, upto = _parts(parts)
    openings = [f"[/{n}]" for n in NAMES]
    if fmt is XML_FORMAT:
        openings = [f"<{n}{end}" for n in NAMES for end in (" ", ">")]
    for cut in range(len(reply) + 1):
        events = _parser(fmt).feed(reply[:cut])
        out = "".join(e.text for e in events if isinstance(e, TextEvent))
        assert upto[cut].startswith(out)
        held = upto[cut][len(out) :]
        assert not held or any(
            opening.startswith(held) or held.startswith(opening) for opening in openings
        ), (reply[:cut], held)
