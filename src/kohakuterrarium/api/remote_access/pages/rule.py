"""Which requests a website somewhere else has sent.

A browser names the website in ``Origin``. One that lies on the internet, or that hides
its name (``null``), is foreign unless KT itself was asked for under the same name.
Pictures, frames and links of a website arrive without an ``Origin``.
"""

import re
from urllib.parse import parse_qsl, urlsplit

from starlette.datastructures import Headers
from starlette.types import Scope

from kohakuterrarium.api.auth.gates.asset_token import scope_has_valid_asset_token
from kohakuterrarium.api.auth.gates.public_requests import (
    host_name,
    is_public_address,
    is_public_name,
)
from kohakuterrarium.api.remote_access.pages.tailnet import TAILNET

# What a browser sends for a page without an address of its own.
NAMELESS = "null"
# A file of another computer, to which Windows signs in as the user.
_SHARE = re.compile(r"""[\s"']*(?:[\\/]{2}|file:(?:[\\/]{2}(?![\\/])|[\\/]{4}))""")


def is_public_page(origin: str) -> bool:
    """Whether an ``Origin`` value is a website on the internet, or cannot be read."""
    try:
        netloc = urlsplit(origin).netloc
    except ValueError:
        return True
    return (
        host_name(netloc).endswith(TAILNET)
        or is_public_name(netloc)
        or is_public_address(netloc)
    )


def foreign_page(scope: Scope) -> str | None:
    """The website that sent the request, when it is not one of KT's own pages."""
    headers = Headers(scope=scope)
    here = host_name(headers.get("host", ""))
    for origin in headers.getlist("origin"):
        if origin == NAMELESS or is_public_page(origin):
            own = bool(here) and host_name(origin.partition("//")[2]) == here
            # The frames of an extension have no name; their files carry a token instead.
            if not own and not scope_has_valid_asset_token(scope):
                return origin
    return None


def _names_share(scope: Scope) -> bool:
    query = scope.get("query_string", b"").decode("latin-1")
    named = (value for _, value in parse_qsl(query))
    return "\\\\" in scope["path"] or any(_SHARE.match(value) for value in named)


def page_after_share(scope: Scope) -> str | None:
    """The website whose picture, frame or link has KT open a file of another computer."""
    headers = Headers(scope=scope)
    if (
        headers.get("sec-fetch-site") != "cross-site"
        or "origin" in headers
        or not scope["path"].startswith("/api/")
        or not _names_share(scope)
    ):
        return None
    sender = headers.get("referer", "")
    if sender and not is_public_page(sender):
        return None
    return "://".join(urlsplit(sender)[:2]) if sender else NAMELESS


__all__ = ["NAMELESS", "foreign_page", "is_public_page", "page_after_share"]
