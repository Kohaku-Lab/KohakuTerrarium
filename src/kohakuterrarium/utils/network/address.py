"""Names and ids in the addresses of the server."""

from urllib.parse import quote


def named(name: str) -> str:
    """A name or an id as one part of a path, whatever signs it holds."""
    return quote(str(name), safe="")


__all__ = ["named"]
