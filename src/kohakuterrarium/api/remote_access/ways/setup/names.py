"""Host names a user types."""

import re
from urllib.parse import urlsplit

from kohakuterrarium.api.remote_access.ways.base import WayError

_LABEL = r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?"
_HOST = re.compile(rf"({_LABEL}\.)+[a-z][a-z0-9-]{{0,61}}[a-z0-9]")


def typed_host(text: str) -> str:
    """The host name in ``text``, which may be a whole address."""
    text = text.strip().lower()
    try:
        host = urlsplit(text if "//" in text else f"//{text}").hostname or ""
        host = host.rstrip(".").encode("idna").decode("ascii")
    except ValueError:
        host = ""
    if len(host) > 253 or not _HOST.fullmatch(host):
        raise WayError("name_invalid")
    return host


__all__ = ["typed_host"]
