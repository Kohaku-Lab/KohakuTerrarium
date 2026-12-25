"""Requests to the server of KT."""

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DEFAULT_URL = "http://127.0.0.1:8001"
#: One request stays open this long; the server answers earlier when there is news.
POLL_SECONDS = 25


class LinkError(Exception):
    """A request the server refused; ``status`` is its HTTP status.

    ``code`` is the word KT gives for the reason, if it gives one.
    """

    def __init__(self, text: str, status: int = 0, code: str = "") -> None:
        super().__init__(text)
        self.status = status
        self.code = code


class Unreachable(LinkError):
    """No KT answers at the address."""


def _opener(url: str) -> urllib.request.OpenerDirector:
    host = urllib.parse.urlsplit(url).hostname or ""
    if host in ("127.0.0.1", "localhost", "::1"):
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener()


def post(url: str, path: str, payload: dict, key: str = "") -> dict[str, Any]:
    """Send one request to ``/api/link``; raises :class:`LinkError`."""
    request = urllib.request.Request(
        f"{url.rstrip('/')}/api/link/{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-KT-Link-Key": key},
    )
    try:
        with _opener(url).open(request, timeout=POLL_SECONDS + 20) as answer:
            return json.loads(answer.read())
    except urllib.error.HTTPError as exc:
        with exc:
            text, code = _detail(exc.read(), exc.code)
            raise LinkError(text, exc.code, code) from exc
    except (OSError, ValueError) as exc:
        raise Unreachable(
            f"KT does not answer at {url} ({exc}).{_no_network()}"
        ) from exc


def _no_network() -> str:
    """What to add where the agent's own shell may be what keeps KT away."""
    if not os.environ.get("CODEX_THREAD_ID"):
        return ""
    return (
        " If KT runs, the sandbox of Codex has no network: run the same command again "
        "outside the sandbox."
    )


def _detail(body: bytes, status: int) -> tuple[str, str]:
    """What an error answer says, and the word it gives for the reason."""
    try:
        detail = json.loads(body)["detail"]
    except (ValueError, KeyError, TypeError):
        return f"KT answered with status {status}.", ""
    if isinstance(detail, dict) and isinstance(detail.get("message"), str):
        return detail["message"], str(detail.get("code") or "")
    return detail if isinstance(detail, str) else json.dumps(detail), ""
