"""The pairing page: one file with nothing to load, and the headers it is sent with."""

import base64
import hashlib
import re
from pathlib import Path

PAGE = Path(__file__).with_name("page.html").read_bytes()


def _allowed(tag: str) -> str:
    """The content policy entry that allows exactly the page's own ``tag`` block."""
    body = re.search(f"<{tag}>(.*?)</{tag}>".encode(), PAGE, re.DOTALL).group(1)
    return f"'sha256-{base64.b64encode(hashlib.sha256(body).digest()).decode()}'"


PAGE_HEADERS = {
    "Content-Type": "text/html; charset=utf-8",
    "Content-Security-Policy": (
        f"default-src 'none'; script-src {_allowed('script')}; "
        f"style-src {_allowed('style')}; connect-src 'self'; "
        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
}

__all__ = ["PAGE", "PAGE_HEADERS"]
