"""What the user gives to an agent outside KT, with the address that leads here."""

from typing import Any
from urllib.parse import urlsplit

from starlette.requests import Request

from kohakuterrarium.link.lines import invitation_text
from kohakuterrarium.utils.network.host_api import is_loopback


def for_the_agent(
    request: Request, code: str, at: str | None, chosen: bool = False
) -> dict[str, Any]:
    """The ``text`` with ``code``; ``at`` is the address the user reaches KT at.

    ``there`` is the best open address of KT for an agent on another computer, where ``at``
    works on this one only, or has no encryption while the open one has. With ``chosen``
    the user named ``at`` for that agent.
    """
    address = at or str(request.base_url)
    only_here = is_loopback(urlsplit(address).hostname or "")
    there = request.app.state.remote_access.open_for_an_agent
    if there and not only_here:
        safer = there.startswith("https:") and address.startswith("http:")
        there = there if safer and not chosen else None
    text = invitation_text(code, address, only_here, there)
    return {"text": text, "there": there}


__all__ = ["for_the_agent"]
