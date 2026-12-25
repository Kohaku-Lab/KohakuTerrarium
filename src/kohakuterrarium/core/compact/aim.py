"""What one compaction works towards, and who writes its summary."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from kohakuterrarium.core.compact.idle.from_cache import FromCache

# Why a compaction began: nobody was there, and the cache was about to run out.
IDLE = "idle"


@dataclass(frozen=True)
class Aim:
    """The limits of one compaction, and why it began."""

    # The prompt size to get to.
    target: int
    # The most tokens of the summary.
    summary: int
    # The ``compact_model`` that holds for it.
    compact_model: str | None = None
    # Empty for one that its size or a person asked for.
    because: str = ""
    # Has the creature's own model write behind the conversation, not from its text.
    behind: "FromCache | None" = None

    @property
    def carried(self) -> int:
        """The most that facts of the summary before may add behind the new one.

        The user's own messages behind it may take as much again.
        """
        return self.summary // 4


__all__ = ["Aim", "IDLE"]
