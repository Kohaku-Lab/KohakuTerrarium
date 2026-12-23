"""Which requests a website somewhere else has sent.

A browser names the website in ``Origin``. One that lies on the internet, or that hides
its name (``null``), is foreign unless KT itself was asked for under the same name.
"""

from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.types import Scope

from kohakuterrarium.api.auth.asset_token import scope_has_valid_asset_token
from kohakuterrarium.api.auth.public_requests import (
    host_name,
    is_public_address,
    is_public_name,
)

# What a browser sends for a page without an address of its own.
NAMELESS = "null"


def is_public_page(origin: str) -> bool:
    """Whether an ``Origin`` value is a website on the internet, or cannot be read."""
    try:
        netloc = urlsplit(origin).netloc
    except ValueError:
        return True
    return is_public_name(netloc) or is_public_address(netloc)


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


__all__ = ["NAMELESS", "foreign_page", "is_public_page"]
