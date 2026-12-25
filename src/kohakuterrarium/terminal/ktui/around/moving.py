"""Lets the session that ktui itself runs go on in the KT server."""

from typing import TYPE_CHECKING

from kohakutui.ui import Card

from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

STAYS = "After /exit it keeps running, and `kt attach` comes back to it."
STOPS = "What a creature does right now is stopped."
NOT_SAVED = (
    "This session is not saved, so it cannot go on there: start it with "
    "`kt ui --daemon <creature>`."
)


async def offer_server(
    shell: "KtuiShell", title: str, question: str, first: str
) -> None:
    """Asks ``question`` with what the move means, and leaves the shell for it; there it
    begins with the command ``first``."""
    store = getattr(shell.focused.agent, "session_store", None)
    lines, actions = [question], [{"id": "close", "label": say("Close")}]
    if store is None:
        lines = [NOT_SAVED]
    else:
        actions.insert(0, {"id": "server", "label": say("Go on there")})
        busy = any(shell.is_busy(entry) for entry in shell.entries.values())
        lines += [STAYS, STOPS] if busy else [STAYS]
    body = " ".join(map(say, lines))
    if await shell.panel(Card(title=title, body=body, actions=actions)) == "server":
        shell.next_in_server = str(store.path), first
        shell.exit()


__all__ = ["offer_server"]
