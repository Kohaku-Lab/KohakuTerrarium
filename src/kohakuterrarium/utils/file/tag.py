"""What tells one state of a file from another."""


def file_tag(modified: int, size: int) -> str:
    """The mark of a file last changed at ``modified`` (nanoseconds) and ``size`` bytes
    long: another one once the file has changed."""
    return f"{modified:x}-{size:x}"


__all__ = ["file_tag"]
