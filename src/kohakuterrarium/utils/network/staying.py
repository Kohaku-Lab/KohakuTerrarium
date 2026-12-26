"""The local address of a sign-in that has ended goes on answering for a while.

A browser that loads the page again gets the same one, not that nobody is there. The next
sign-in ends it, since it may need the port.
"""

import asyncio
from collections.abc import Callable

STAY_SECONDS = 30.0

_staying: set[asyncio.Task[None]] = set()


def stay(close: Callable[[], None]) -> None:
    """Call ``close`` once the time is over, the next sign-in begins or the loop ends."""
    staying = asyncio.create_task(asyncio.sleep(STAY_SECONDS))
    _staying.add(staying)
    staying.add_done_callback(lambda _: close())
    staying.add_done_callback(_staying.discard)


async def end_stays() -> None:
    """Close the addresses of this event loop that still answer."""
    loop = asyncio.get_running_loop()
    earlier = [one for one in list(_staying) if one.get_loop() is loop]
    for one in earlier:
        one.cancel()
    await asyncio.gather(*earlier, return_exceptions=True)


__all__ = ["STAY_SECONDS", "end_stays", "stay"]
