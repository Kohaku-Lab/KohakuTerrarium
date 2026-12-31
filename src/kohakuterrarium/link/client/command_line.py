"""The words ``kt-link`` understands."""

import argparse
import math
import os
import sys
import time
from collections.abc import Callable

from kohakuterrarium.link.client.asking import ask_cmd
from kohakuterrarium.link.client.fetching import get_cmd
from kohakuterrarium.link.client.joining import join_cmd, leave_cmd, status_cmd
from kohakuterrarium.link.client.printing import remark
from kohakuterrarium.link.client.seats import no_seat
from kohakuterrarium.link.client.server import DEFAULT_URL, LinkError
from kohakuterrarium.link.client.talking import (
    call_cmd,
    decide_cmd,
    listen_cmd,
    read_cmd,
    send_cmd,
    skill_cmd,
    spawn_cmd,
    tools_cmd,
    who_cmd,
)
from kohakuterrarium.link.client.waking import hear_cmd, wait_cmd


def _time(text: str) -> float:
    try:
        return float(text)
    except ValueError:
        pass
    for form in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%H:%M:%S", "%H:%M"):
        try:
            parsed = time.strptime(text, form)
        except ValueError:
            continue
        if not form.startswith("%Y"):
            today = time.localtime()
            parsed = (*today[:3], *parsed[3:6], *today[6:8], -1)
        else:
            parsed = (*parsed[:8], -1)
        return time.mktime(parsed)
    raise argparse.ArgumentTypeError(
        f"{text!r} is no time; write 14:30 or '2026-01-31 14:30:00'"
    )


def _seconds(text: str) -> float:
    number = float(text)
    if math.isnan(number):
        raise argparse.ArgumentTypeError(f"{text!r} is no number of seconds")
    return number


def _name(word: str) -> str:
    """A name as it was meant: in cmd.exe single quotes stay part of the word."""
    quoted = len(word) > 1 and word[0] == word[-1] == "'"
    return word[1:-1] if quoted else word


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kt-link", description="Take part in a KohakuTerrarium session."
    )
    parser.add_argument(
        "--as", dest="as_name", default="", metavar="NAME", help="which seat you use"
    )
    parser.add_argument("--home", help=argparse.SUPPRESS)
    parser.add_argument("--json", action="store_true", help="print JSON")
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, run: Callable, about: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=about, description=about)
        # Also accepted after the command, without undoing what stood before it.
        sub.add_argument("--as", dest="as_name", default=argparse.SUPPRESS)
        sub.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
        sub.set_defaults(run=run)
        return sub

    sub = add("join", join_cmd, "Take the place an invitation gives you.")
    sub.add_argument("code")
    sub.add_argument("--name", default=_default_name(), help="what you are called")
    sub.add_argument("--at", metavar="URL", help=f"address of KT ({DEFAULT_URL})")
    sub.add_argument(
        "--no-wake",
        action="store_true",
        help="set nothing up that wakes you: no hook, no program beside Codex",
    )
    add("who", who_cmd, "Show who is here and which channels or sessions there are.")
    for name, run, about in (
        ("send", send_cmd, "Write to a creature, '#channel', session or user."),
        (
            "ask",
            ask_cmd,
            "Write to one creature and print its answer, or ask the user.",
        ),
    ):
        sub = add(name, run, about)
        sub.add_argument("to", type=_name)
        sub.add_argument("text", nargs="?", help="standard input when left out")
    sub.add_argument(
        "--for",
        dest="seconds",
        type=_seconds,
        help="seconds to wait for the answer: 100, for the user 0",
    )
    card = sub.add_argument_group("for the user, who gets a card with buttons")
    card.add_argument("--text", dest="say", help="more about it; - for standard input")
    for name, about in (
        ("--show", "file, picture, link, pearl or 'git diff main' to look at"),
        ("--option", "'NAME: note' to choose; each one its own --option"),
        ("--then", "command you run after a yes, not before"),
        ("--ran", "command you ran, as proof"),
    ):
        card.add_argument(name, action="append", default=[], help=about)
    for name, about in (
        ("--yes", "what you do after a yes"),
        ("--undo", "how to take that back later"),
        ("--until", "when it is too late"),
        ("--id", "question this is the next version of"),
        ("--close", "what the user said to it elsewhere; ends --id"),
    ):
        card.add_argument(name, default="", help=about)
    commands.choices["send"].add_argument(
        "--reply",
        type=_name,
        metavar="ID",
        help="message of the '#channel' that this answers",
    )
    sub = add("wait", wait_cmd, "End when somebody writes to you, and print it.")
    sub.add_argument("--for", dest="seconds", type=_seconds, help="seconds at most")
    sub.add_argument(
        "--only",
        action="append",
        type=_name,
        default=[],
        help="wake for this name or '#channel' only",
    )
    sub.add_argument("--wake", choices=["codex"], help="stay, and prompt this agent")
    sub = add("read", read_cmd, "Read what was said before.")
    sub.add_argument(
        "where",
        nargs="?",
        type=_name,
        metavar="WHERE",
        help="one '#channel', or NAME: what you and they wrote to each other; "
        "in the whole KT a session",
    )
    sub.add_argument("--after", type=_time, metavar="TIME", help="14:30 or a date too")
    sub.add_argument("--last", type=int, metavar="N", help="default 20")
    sub = add("get", get_cmd, "Copy a picture or file of a message into your folder.")
    sub.add_argument(
        "files", nargs="+", metavar="ID", help="as the message has it: 1a2b3c.1"
    )
    for name, about in (
        ("listen", "Hear a channel, or in the whole KT a session."),
        ("mute", "Stop hearing it."),
    ):
        add(name, listen_cmd, about).add_argument("channel", type=_name, metavar="NAME")
    for name, about in (
        ("allow", "In the whole KT: let the tool call run that a creature waits with."),
        ("deny", "In the whole KT: refuse that call."),
    ):
        add(name, decide_cmd, about).add_argument("to", metavar="SESSION/CREATURE")
    add("tools", tools_cmd, "List what else you may do.")
    sub = add("call", call_cmd, "Run one of these tools.")
    sub.add_argument("tool")
    sub.add_argument(
        "values",
        nargs="*",
        metavar="NAME=VALUE",
        help="its arguments, or one JSON object, here or on standard input",
    )
    sub = add(
        "spawn", spawn_cmd, "Add a creature, or in the whole KT a session, with a task."
    )
    sub.add_argument("config", help="config path or '@package/creatures/name'")
    sub.add_argument("text", nargs="?", metavar="TASK", help="or on standard input")
    sub.add_argument("--name")
    sub.add_argument("--channel", action="append", help="channel it joins")
    sub.add_argument("--project", help="in the whole KT: project or folder it works in")
    sub.add_argument("--machine", help="in the whole KT: other machine it runs on")
    # Without a help it is not listed.
    commands.add_parser("hear").set_defaults(run=hear_cmd)
    add("status", status_cmd, "List the sessions joined from this machine.")
    add("leave", leave_cmd, "Give your place back.")
    add("skill", skill_cmd, "Print the instructions for an agent.")
    return parser


def _default_name() -> str:
    if os.environ.get("CLAUDE_CODE_SESSION_ID"):
        return "claude"
    return "codex" if os.environ.get("CODEX_THREAD_ID") else "guest"


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = _parser().parse_args(argv)
    if args.home:
        os.environ["KT_LINK_HOME"] = args.home
    try:
        args.run(args)
    except LinkError as exc:
        remark(str(exc))
        return 1
    except PermissionError as exc:
        remark(no_seat(exc))
        return 1
    except KeyboardInterrupt:
        return 130
    return 0
