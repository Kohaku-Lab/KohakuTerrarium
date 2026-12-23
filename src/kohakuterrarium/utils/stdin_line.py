"""Wait for a line of standard input; the wait can end before the line comes."""

import asyncio
import sys
from collections.abc import Callable
from concurrent.futures import Future
from typing import Any, TypeVar

from kohakuterrarium.utils.async_utils import start_in_daemon_thread

T = TypeVar("T")

# Reads that nobody waits for any more, with the stdin they read from.
_left: list[tuple[Any, Future]] = []


async def next_line(read: Callable[[], T], stopped: asyncio.Event) -> T | None:
    """
    Return what the blocking ``read`` returns, or None once ``stopped`` is set.

    A read that is given up on goes on in its daemon thread, where it holds
    neither the event loop nor the end of the process. The next call takes its
    line over instead of starting another read.
    """
    stdin = sys.stdin
    reads = [future for source, future in _left if source is stdin]
    _left.clear()
    future = reads.pop(0) if reads else start_in_daemon_thread(read)
    _left.extend((stdin, other) for other in reads)

    line = asyncio.wrap_future(future)
    stop = asyncio.ensure_future(stopped.wait())
    taken = False
    try:
        await asyncio.wait({line, stop}, return_when=asyncio.FIRST_COMPLETED)
        taken = line.done()
        return line.result() if taken else None
    finally:
        stop.cancel()
        if not taken:
            line.cancel()
            _left.append((stdin, future))
