"""Which device a request comes from, to give it back what was chosen there.

It proves nothing and opens nothing: a device that names another one sees how large the
text is there.
"""

import re
import secrets
from urllib.parse import urlsplit

from starlette.requests import HTTPConnection
from starlette.responses import Response

from kohakuterrarium.api.auth.gates.caller import is_at_the_computer
from kohakuterrarium.api.auth.gates.entrance_mark import device_of
from kohakuterrarium.api.auth.gates.page_mark import page_of
from kohakuterrarium.studio.identity.ui_prefs import at_this_computer

COOKIE = "kt_browser"
_SECONDS = 400 * 24 * 3600
_VALUE = re.compile(r"[\w-]{22}", re.ASCII)


def known_device(
    conn: HTTPConnection, answer: Response, screen: str = "desktop"
) -> tuple[str, ...]:
    """The names of the device, its own first; none for a page of another address.

    A browser is known by a cookie, which ``answer`` gives it for a long time from now;
    the port of the address does not matter to it. One on this computer is this computer too,
    apart by its ``screen``.
    """
    if (paired := device_of(conn.scope)) is not None:
        return (f"paired:{paired.id}",)
    if (page := page_of(conn.scope)) is not None:
        return (f"page:{page.id}",)
    here = (at_this_computer(screen),) if is_at_the_computer(conn) else ()
    sent = conn.cookies.get(COOKIE, "")
    is_sent = _VALUE.fullmatch(sent) is not None
    host = conn.headers.get("host", "")
    origins = conn.headers.getlist("origin")
    if not is_sent and any(urlsplit(one).netloc != host for one in origins):
        return here
    value = sent if is_sent else secrets.token_urlsafe(16)
    answer.set_cookie(
        COOKIE,
        value,
        max_age=_SECONDS,
        path="/",
        secure=conn.url.scheme == "https",
        httponly=True,
        samesite="lax",
    )
    if here and not is_sent and conn.scope.get("method") != "GET":
        # A program on this computer, which keeps no cookies.
        return here
    return (f"browser:{value}", *here)


__all__ = ["COOKIE", "known_device"]
