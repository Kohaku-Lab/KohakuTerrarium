"""Have a server resume a saved session, and say meanwhile when it converts that first."""

from collections.abc import Awaitable, Callable
from typing import Any

from kohakuterrarium.terminal.ktui.words import say

# The key of the notice: a newer one takes the place of the last.
ABOUT = "resuming"
# One comes every second; the last goes by itself.
_SHOWN_SECONDS = 5.0


async def resumed(
    post: Callable[[str], Awaitable[Any]], path: str, notify: Callable[..., Any]
) -> Any:
    """What the server answers once the resume at ``path`` is over, however long it takes.

    ``post`` asks for an address and gives the answer, ``notify`` shows a line above the
    input. A server that does not tell how far it is answers once.
    """
    notify(say("the server starts it…"), "info", key=ABOUT)
    answer = await post(f"{path}?wait=false")
    while isinstance(answer, dict) and answer.get("operation"):
        if answer.get("converts"):
            seconds = answer["seconds"]
            line = say(
                "converting to the new format, once: {percent}% · {minutes}:{seconds} · keep KT running, or it starts over",
                percent=answer["done"],
                minutes=seconds // 60,
                seconds=f"{seconds % 60:02d}",
            )
            notify(line, "info", ttl=_SHOWN_SECONDS, key=ABOUT)
        answer = await post(f"{path}?operation={answer['operation']}")
    return answer


__all__ = ["resumed"]
