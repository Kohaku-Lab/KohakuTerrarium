"""Requests of ``kt gem`` to the running server."""

import json
import os
from typing import Any

import httpx


class Refused(Exception):
    """The server said no; the text is for the user."""


def headers() -> dict[str, str]:
    token = os.environ.get("KT_HOST_TOKEN")
    return {"X-KT-Host-Token": token} if token else {}


def ask(server: httpx.Client, method: str, path: str, **more: Any) -> Any:
    response = server.request(method, f"/api/gems{path}", **more)
    if response.is_success:
        return response.json()
    try:
        detail = response.json()["detail"]
    except (KeyError, TypeError, ValueError):
        detail = response.text
    raise Refused(detail if isinstance(detail, str) else as_json(detail))


def typed(name: str) -> str:
    """The name of a Gem as it is typed in a command."""
    return f'"{name}"' if " " in name else name


def as_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


__all__ = ["Refused", "as_json", "ask", "headers", "typed"]
