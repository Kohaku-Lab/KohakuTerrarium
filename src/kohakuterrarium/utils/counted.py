"""A number with its noun, for texts people read."""


def counted(count: int, noun: str) -> str:
    """``1 creature``, ``2 creatures``."""
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"
