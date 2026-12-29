"""What the user gives to an agent outside KT, with the address that leads here."""

from typing import Any
from urllib.parse import urlsplit

from starlette.requests import Request

from kohakuterrarium.link.lines import invitation_text
from kohakuterrarium.utils.network.host_api import is_loopback


def for_the_agent(request: Request, code: str, at: str | None) -> dict[str, Any]:
    """The ``text`` with ``code``; ``at`` is the address the user reaches KT at.

    ``there`` is the open address of KT for an agent on another computer, where ``at``
    works on this one only.
    """
    address = at or str(request.base_url)
    only_here = is_loopback(urlsplit(address).hostname or "")
    there = request.app.state.remote_access.open_at if only_here else None
    text = invitation_text(code, address, only_here, there)
    return {"text": text, "there": there}


__all__ = ["for_the_agent"]
