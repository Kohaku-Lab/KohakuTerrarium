"""Have what looks at something every so often wake the process at the same moments."""

import time

_NEAR = 0.1


def until_next(seconds: float) -> float:
    """How long to wait for the next whole multiple of ``seconds``.

    The clock is the same for every part and every process of this computer, so parts
    with the same rhythm wake once together and not each by itself. A multiple that is
    so near that a timer may just have come for it is left out.
    """
    left = seconds - time.monotonic() % seconds
    return left if left > seconds * _NEAR else left + seconds


__all__ = ["until_next"]
