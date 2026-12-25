"""The pictures and videos one request made, and what the service said of their cost."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

# xAI counts dollars in ticks; OpenRouter says them as ``cost``.
_TICKS = 10_000_000_000

# Called with the answer of a service, as soon as it has made something.
Told = Callable[[Mapping[str, Any]], None]


@dataclass(frozen=True)
class MediaMade:
    """What one request made with ``model``: so many pictures or videos."""

    model: str
    pictures: int = 0
    videos: int = 0
    seconds: float = 0
    # "1024x1536" for pictures, "720p, 8 s" for a video.
    size: str = ""
    usage: Mapping[str, Any] = field(default_factory=dict)

    @property
    def told_dollars(self) -> float | None:
        """The dollars the service itself names, if it does."""
        for name, parts in (("cost_in_usd_ticks", _TICKS), ("cost", 1)):
            told = self.usage.get(name)
            if type(told) in (int, float) and told > 0:
                return told / parts
        return None


def usage_in(answer: Mapping[str, Any]) -> Mapping[str, Any]:
    """The ``usage`` of an answer, empty when it has none."""
    usage = answer.get("usage")
    return usage if isinstance(usage, Mapping) else {}


def nobody(_answer: Mapping[str, Any]) -> None:
    """A :data:`Told` for a caller that does not count."""


__all__ = ["MediaMade", "Told", "nobody", "usage_in"]
