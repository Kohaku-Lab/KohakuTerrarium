"""The page that the filter of a company or a school shows in place of an answer."""

import re
from collections.abc import Mapping
from html import unescape

_STATUSES = (403, 451, 503)
# Names of filters, and what their pages say; a website has its own words.
_MARKS = (
    *("web page blocked", "web filter", "webfilter", "content filter"),
    *("url filter", "url category", "content categorization", "err_access_denied"),
    *("company policy", "corporate policy", "acceptable use policy"),
    *("internet access policy", "your network administrator", "blocked by your"),
    *("fortiguard", "fortinet", "zscaler", "netskope", "forcepoint", "websense"),
    *("blue coat", "bluecoat", "web gateway", "cisco umbrella", "opendns"),
    *("ironport", "sonicwall", "sophos", "watchguard", "check point usercheck"),
    *("palo alto networks", "securly", "goguardian", "lightspeed systems"),
    *("smoothwall", "iboss", "contentkeeper", "sangfor"),
    *("上网行为", "深信服", "上網行為"),
)
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_LONGEST = 65536
_TITLE_LIMIT = 80


def may_be_a_filter(status: int, headers: Mapping[str, str], accept: str = "") -> bool:
    """Whether an answer is worth reading for :func:`shown_instead`.

    ``accept`` is what the request asked for: a page is no answer to a program that
    asked for JSON, whatever its status.
    """
    page = "html" in (headers.get("content-type") or "").lower()
    return page and (status in _STATUSES or status == 200 and "json" in accept)


def shown_instead(page: str) -> str:
    """What came instead, in words, when ``page`` is one of a filter; else ``""``."""
    seen = page[:_LONGEST]
    if not any(mark in seen.lower() for mark in _MARKS):
        return ""
    title = _TITLE.search(seen)
    name = " ".join(unescape(title[1]).split())[:_TITLE_LIMIT] if title else ""
    return f'the page "{name}" came instead' if name else "another page came instead"


__all__ = ["may_be_a_filter", "shown_instead"]
