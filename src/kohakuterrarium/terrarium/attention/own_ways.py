"""How a creature reaches its group that has other tools for it than those of a group."""

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class OwnWays:
    """The words for what it does in place of ``group_send``, ``send_channel`` and
    ``group_channel``.

    ``direct`` and ``room`` are the calls that write to a creature and to a channel.
    ``answers`` tells of a creature, or of a channel as ``#name``, how an answer gets
    there, and ``reads`` how the earlier messages of a channel are read.
    """

    direct: str
    room: str
    answers: Callable[[str], str]
    reads: Callable[[str], str]

    def fitted(self, text: str) -> str:
        """``text`` about a group with these ways in the place of the usual ones."""
        text = text.replace("`group_send`", f"`{self.direct}`")
        return text.replace("- a channel:", f"- a channel, `{self.room}`:")


__all__ = ["OwnWays"]
