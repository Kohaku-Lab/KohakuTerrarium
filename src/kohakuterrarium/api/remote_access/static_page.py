"""A page that is one file with nothing to load, and the headers it is sent with."""

import base64
import hashlib
import re
from pathlib import Path


def _allowed(content: bytes, tag: str) -> str:
    """The content policy entry that allows exactly the page's own ``tag`` block."""
    body = re.search(f"<{tag}>(.*?)</{tag}>".encode(), content, re.DOTALL).group(1)
    return f"'sha256-{base64.b64encode(hashlib.sha256(body).digest()).decode()}'"


def read_page(path: Path) -> tuple[bytes, dict[str, str]]:
    """The page, and headers that let it run only its own script and style."""
    content = path.read_bytes()
    policy = (
        f"default-src 'none'; script-src {_allowed(content, 'script')}; "
        f"style-src {_allowed(content, 'style')}; connect-src 'self'; "
        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    )
    return content, {
        "Content-Type": "text/html; charset=utf-8",
        "Content-Security-Policy": policy,
    }


__all__ = ["read_page"]
