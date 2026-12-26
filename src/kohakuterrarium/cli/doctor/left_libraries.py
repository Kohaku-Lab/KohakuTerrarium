"""The part of ``kt doctor`` about libraries that an earlier KT left."""

from kohakuterrarium.cli.words import say
from kohakuterrarium.packages.libraries.left_behind import left_behind
from kohakuterrarium.utils.install.kind import clear_command
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def left_lines() -> list[str]:
    """What is left and the one command that removes it; empty when nothing is."""
    try:
        left = left_behind()
    except Exception:  # The doctor has other things to tell.
        logger.warning("cannot tell which libraries are needed", exc_info=True)
        return []
    if left is None:
        return []
    said = (
        "An earlier KT left libraries that nothing here needs any more ({size} MB): "
        "{names}. They do no harm. If you do not use them yourself, remove them with:"
    )
    size = max(1, round(left.size / 1_000_000))
    return [
        say(said, size=size, names=", ".join(left.names)),
        f"  {clear_command(left.names)}",
    ]


__all__ = ["left_lines"]
