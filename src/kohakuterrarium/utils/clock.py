"""The clock of what waits for a time of day, however long that is."""

import asyncio
import time

# A sleeping machine and a changed clock are noticed after this long at the latest.
LOOK_AGAIN_S = 60.0


class Clock:
    """The time of this computer."""

    def now(self) -> float:
        return time.time()

    async def wait_until(self, at: float, changed: asyncio.Event) -> None:
        """Return when it is ``at`` or ``changed`` is set."""
        while (left := at - self.now()) > 0 and not changed.is_set():
            try:
                await asyncio.wait_for(changed.wait(), min(left, LOOK_AGAIN_S))
            except asyncio.TimeoutError:
                continue


__all__ = ["Clock", "LOOK_AGAIN_S"]
