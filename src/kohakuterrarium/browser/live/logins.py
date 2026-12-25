"""What a page shows of a login, without what was typed and what a cookie holds."""

from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

FIELDS_JS = """() => {
  const shown = [...document.querySelectorAll('input[type="password"]')]
    .filter((one) => one.getClientRects().length > 0)
  return { asks: shown.length > 0, filled: shown.some((one) => one.value !== "") }
}"""
# They tell a person from a program, and are no login.
_OF_CHECKS = ("cf_", "__cf")


@dataclass(frozen=True)
class LoginSigns:
    """The page in front: its website, its password fields, its server's cookies by name."""

    host: str
    asks: bool = False
    filled: bool = False
    cookies: frozenset[str] = frozenset()


def signs_of(url: str, fields: list[Any], cookies: list[dict]) -> LoginSigns | None:
    """The signs of the page at ``url``; ``None`` for one that is no website."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    names = {
        cookie["name"]
        for cookie in cookies
        if cookie.get("httpOnly")
        and _is_of(parts.hostname, cookie.get("domain", ""))
        and not cookie["name"].startswith(_OF_CHECKS)
    }
    found = [one for one in fields if isinstance(one, dict)]
    return LoginSigns(
        parts.hostname.removeprefix("www."),
        any(one.get("asks") for one in found),
        any(one.get("filled") for one in found),
        frozenset(names),
    )


def _is_of(host: str, domain: str) -> bool:
    domain = domain.lstrip(".")
    return host == domain or host.endswith(f".{domain}")
