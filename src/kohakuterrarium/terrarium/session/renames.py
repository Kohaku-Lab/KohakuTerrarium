"""Names a session's records get in another store when a record key changes."""

from collections.abc import Mapping

_ATTACHED = ":attached:"


def renamed(namespace: str, renames: Mapping[str, str]) -> str:
    """``namespace`` with its record key, also as attachment host, replaced."""
    host, attached, rest = namespace.partition(_ATTACHED)
    return f"{renames.get(host, host)}{attached}{rest}"
