"""The format marker in a session's ``meta`` table."""

from typing import Any


def format_marker(meta: Any) -> int | None:
    """The recorded format version; None while the file carries no marker.

    A marker that is no number reads as 0, older than every format.
    """
    version = meta.get("format_version")
    if version is None:
        return None
    if isinstance(version, str) and version.isdigit():
        version = int(version)
    return version if type(version) is int else 0
