"""How to get a Gems (``/gems``), and what those of the server use in a month.

It lives in a KT server, so it is set up beside ktui.
"""

import asyncio
from typing import TYPE_CHECKING

from kohakutui.ui import Card

from kohakuterrarium.builtins.ktui.remote_errors import RemoteError
from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.studio.gems.record.settings import GemSettings
from kohakuterrarium.studio.gems.talk.kinds import a_month
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

logger = get_logger(__name__)

of_a_new_one = deferred("kohakuterrarium.studio.gems.uses:a_month")

HOW = (
    "A Gems is a creature that looks after your whole KT. It wakes by itself, at least once a "
    "day, and tells you what is worth knowing, in Discord, Telegram or QQ too.\n\n"
    "Set one up in a terminal. The first line makes it, the second talks with it here, the "
    "third links a chat app:\n\n"
    '```\nkt gems new Ruby --for "keep my projects tidy"\nkt gems open Ruby\nkt gems connect Ruby\n```'
)


async def show_how(shell: "KtuiShell") -> None:
    close = [{"id": "close", "label": say("Close")}]
    body = f"{await _uses(shell)}\n\n{say(HOW)}"
    await shell.panel(Card(title="Gems", body=body, actions=close))


async def _uses(shell: "KtuiShell") -> str:
    """What each Gems of the server uses in a month, or what a new one would."""
    usual = GemSettings().rhythm
    if getattr(shell.engine, "keeps_running", False):
        session = shell.engine.session
        try:
            lines = []
            for gem in await session.get("/api/gems"):
                if gem["next_wake"] is None:
                    continue
                gem = await session.get(f"/api/gems/{gem['id']}")
                asked = {"model": gem["model"], "gem": gem["id"]}
                told = await session.get("/api/gems/options/month", **asked)
                said = a_month(told, gem["settings"]["rhythm"], say)
                lines.append(f"**{gem['name']}**: {said}")
            if lines:
                return "\n\n".join(lines)
            told = await session.get("/api/gems/options/month")
            return a_month(told, usual, say)
        except RemoteError as exc:
            logger.debug("what a Gems uses is not known", error=str(exc))
    return a_month(await asyncio.to_thread(of_a_new_one, None, ""), usual, say)


__all__ = ["show_how"]
