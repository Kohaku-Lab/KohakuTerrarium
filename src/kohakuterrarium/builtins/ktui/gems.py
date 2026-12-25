"""How to get a Gems (``/gems``). It lives in a KT server, so it is set up beside ktui."""

from typing import TYPE_CHECKING

from kohakutui.ui import Card

from kohakuterrarium.builtins.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

HOW = (
    "A Gems is a creature that looks after your whole KT. It wakes by itself, at least once a "
    "day, and tells you what is worth knowing, in Discord, Telegram or QQ too.\n\n"
    "Set one up in a terminal. The first line makes it, the second talks with it here, the "
    "third links a chat app:\n\n"
    '```\nkt gems new Ruby --for "keep my projects tidy"\nkt gems open Ruby\nkt gems connect Ruby\n```'
)


async def show_how(shell: "KtuiShell") -> None:
    close = [{"id": "close", "label": say("Close")}]
    await shell.panel(Card(title="Gems", body=say(HOW), actions=close))


__all__ = ["show_how"]
