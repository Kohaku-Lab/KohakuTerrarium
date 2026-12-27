"""How fast a way is, and whether a download that goes on had better take another one."""

import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from kohakuterrarium.launcher.outside.fetch import opened

# How long the first way may take to answer when there are others.
ANSWER_S = 6.0
# Below this many bytes a second another way is looked for.
CRAWL = 100_000
LOOK_AFTER_S, LOOK_AGAIN_S = 8.0, 60.0
_CLEARLY = 2.0
# How long a piece has to be waited for before a speed is told from it.
_LEAST_S = 1.0
_SAMPLE, _SAMPLE_S = 512 * 1024, 4.0


@dataclass(frozen=True)
class Sample:
    """The ``size`` that came of a beginning, and the bytes a second it came with."""

    size: int = 0
    speed: float = 0.0


def sample_of(url: str) -> Sample:
    """The beginning of ``url``, thrown away; empty when it does not come. Blocks for
    ten seconds at most."""
    headers = {"Range": f"bytes=0-{_SAMPLE - 1}", "User-Agent": "KohakuTerrarium/1"}
    request, got, begun = urllib.request.Request(url, headers=headers), 0, 0.0
    try:
        with opened(request, timeout=ANSWER_S, connect=ANSWER_S) as answer:
            begun = time.monotonic()
            while got < _SAMPLE and time.monotonic() - begun < _SAMPLE_S:
                if not (piece := answer.read1(65536)):
                    break
                got += len(piece)
    except OSError:
        if not got:
            return Sample()
    # A small file is there at once: nothing is said to be faster than that allows.
    return Sample(got, got / max(time.monotonic() - begun, 0.1))


def samples_of(urls: list[str]) -> dict[str, Sample]:
    """As :func:`sample_of` for several at once."""
    if not urls:
        return {}
    with ThreadPoolExecutor(len(urls), thread_name_prefix="kt-ways") as pool:
        return dict(zip(urls, pool.map(sample_of, urls)))


def speeds_of(urls: list[str]) -> dict[str, float]:
    return {url: sample.speed for url, sample in samples_of(urls).items()}


class Watch:
    """Looks after a download from one of several ways.

    While it crawls, the ``others`` are measured beside it, and it goes on meanwhile.
    Only the time in which a piece is waited for counts (:meth:`waits`), so a busy
    computer is not taken for a slow network.
    """

    def __init__(self, others: list[str]) -> None:
        self._others = others
        self._from, self._waited, self._bytes = time.monotonic(), 0.0, 0
        self._after = LOOK_AFTER_S
        self._before = 0.0
        self._found: dict[str, float] | None = None
        self._looking = False

    def waits(self) -> None:
        """From now on the next piece is waited for; it is not before that."""
        self._from = time.monotonic()

    def arrived(self, count: int) -> str:
        """Count what came; the address that is clearly faster, once one is known."""
        if not self._others:
            return ""
        self._bytes += count
        self._waited += time.monotonic() - self._from
        self.waits()
        found = self._found is not None
        if self._waited < (min(_LEAST_S, self._after) if found else self._after):
            return ""
        speed = self._bytes / max(self._waited, 0.001)
        if found:
            # What the computer or its line is too slow for, the others are slow at too.
            speed = max(speed, self._before)
            best = max(self._found, key=self._found.get)
            faster = self._found[best] > max(speed, 1.0) * _CLEARLY
            self._begin_again()
            return best if faster and speed < CRAWL else ""
        if speed >= CRAWL:
            self._begin_again()
        elif not self._looking:
            self._looking = True
            self._before, self._waited, self._bytes = speed, 0.0, 0
            threading.Thread(target=self._look, daemon=True).start()
        return ""

    def _look(self) -> None:
        self._found = speeds_of(self._others)

    def _begin_again(self) -> None:
        self._waited, self._bytes = 0.0, 0
        # One that is slow without a better way is not asked about all the time.
        self._after = LOOK_AGAIN_S if self._looking else LOOK_AFTER_S
        self._found, self._looking = None, False


__all__ = ["ANSWER_S", "CRAWL", "Sample", "Watch", "samples_of", "speeds_of"]
