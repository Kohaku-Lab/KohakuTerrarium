"""The page of a KT of this user that runs already."""

from kohakuterrarium.hosting.desktop_launch import PAGE_PATH, home_url, launch_url
from kohakuterrarium.utils.deferred import deferred, deferred_module

httpx = deferred_module("httpx")
_ask = deferred("kohakuterrarium.terminal.ktui.remote.servers:ask")


def page_address(port: int) -> str | None:
    """The address that opens the page of the KT at ``port``, "" when it has none; None
    while it is silent. Blocking."""
    try:
        with _ask(home_url(port)) as http:
            answer = http.get("/")
            shown = answer.headers.get("content-type", "").startswith("text/html")
            if not (answer.is_success and shown):
                return ""
            if not http.auth.headers:
                return home_url(port)
            given = http.post(PAGE_PATH)
            return launch_url(port, given.raise_for_status().json()["token"])
    except httpx.TransportError:
        return None
    except (httpx.HTTPError, KeyError, ValueError):
        return ""


__all__ = ["page_address"]
