"""Options of ``kt gems``."""

from typing import Any

from kohakuterrarium.cli.parser.numbers import finite_seconds
from kohakuterrarium.studio.gems.record.settings import RHYTHMS

KINDS = {
    "mine": "only for you: the whole conversation appears there",
    "group": "a group: only what it says there appears there",
}


def add_gem_subparser(subparsers: Any) -> None:
    """Wire ``kt gems <subcommand>`` onto the top-level parser."""
    parser = subparsers.add_parser(
        "gems", help="Gems: your assistants, which also look in by themselves"
    )
    parser.add_argument(
        "--json", action="store_true", help="Print the answer as JSON for programs"
    )
    sub = parser.add_subparsers(dest="gem_command")

    sub.add_parser("list", help="All Gems, and when each wakes next")
    new = sub.add_parser("new", help="Set up a Gems; it wakes at once")
    new.add_argument(
        "name", nargs="?", help="Its name; without one it gets the name of a gem"
    )
    new.add_argument(
        "--for",
        dest="purpose",
        help="What you would like it to help with, and how it speaks",
    )
    new.add_argument(
        "--folder",
        action="append",
        dest="folders",
        help="A folder you care about most; it sees all others too",
    )
    new.add_argument("--model", help="Its model (default: your default model)")
    new.add_argument("--creature", help="Creature it is made from")
    new.add_argument("--rhythm", choices=RHYTHMS, help="How its days run")
    new.add_argument(
        "--remember",
        action="store_true",
        help="Remember earlier things: KT installs kt-biome for it, and it uses tokens of its own whenever something new reaches it",
    )

    for name, about in (
        ("show", "Its state and settings"),
        ("open", "Talk to it in the terminal UI"),
        ("wake", "Wake it now"),
        ("remove", "Remove it, its list and its diary; sessions stay"),
    ):
        sub.add_parser(name, help=about).add_argument("gem", metavar="name")
    rest = sub.add_parser("rest", help="Let it rest until the next morning")
    rest.add_argument("gem", metavar="name")
    rest.add_argument("--end", action="store_true", help="End the rest now")
    diary = sub.add_parser("diary", help="What it did, newest first")
    diary.add_argument("gem", metavar="name")
    diary.add_argument("-n", type=int, default=10, help="How many entries")
    work = sub.add_parser("work", help="Its list; with words: a new entry")
    work.add_argument("gem", metavar="name")
    work.add_argument("what", nargs="*")
    work.add_argument("--wake", help="When, such as 'daily 08:30'")
    add_chat_commands(sub)
    change = sub.add_parser("set", help="Change a setting: key=value ...")
    change.add_argument("gem", metavar="name")
    change.add_argument("values", nargs="+", metavar="key=value")


def add_chat_commands(sub: Any) -> None:
    connect = sub.add_parser("connect", help="Talk to it in a chat app, as Discord")
    connect.add_argument("gem", metavar="name")
    connect.add_argument("--app", help="The chat app; asked for when there are several")
    chat = sub.add_parser("chat", help="Where it is connected, and who is heard there")
    chat.add_argument("gem", metavar="name")
    chat.add_argument("--place", help="Change this place, by the name that is shown")
    chat.add_argument("--kind", choices=KINDS, help="mine: only for you; or a group")
    chat.add_argument("--everybody", choices=("on", "off"), help="Hear all in a group")
    chat.add_argument(
        "--collect",
        type=finite_seconds,
        metavar="SECONDS",
        help="Wait this long for more words",
    )
    chat.add_argument(
        "--typing", choices=("on", "off"), help="Show that it writes an answer"
    )
    chat.add_argument("--hear", metavar="NAME", help="Hear somebody who wrote there")
    chat.add_argument("--ignore", metavar="NAME", help="Hear somebody no longer")
    chat.add_argument("--forget", action="store_true", help="Leave the place")
    chat.add_argument("--check", action="store_true", help="Connect again now")
    chat.add_argument("--disconnect", metavar="BOT", help="Remove a bot and its token")
