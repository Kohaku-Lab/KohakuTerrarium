"""JSON as every reader takes it, a browser too."""

import json
from collections.abc import Callable
from typing import Any

_FORM = {"ensure_ascii": False, "allow_nan": False, "separators": (",", ":")}
_encode = json.JSONEncoder(**_FORM).encode


def json_text(value: Any, default: Callable[[Any], Any] | None = None) -> str:
    """``value`` as JSON; NaN and the infinities, which JSON lacks, are ``null``.

    ``default`` turns what JSON has no form for into something it has. Without it
    such a value is a ``TypeError``; one that holds itself is a ``ValueError``.
    """
    encode = json.JSONEncoder(**_FORM, default=default).encode if default else _encode
    try:
        return encode(value)
    except ValueError:
        text = json.dumps(value, default=default)
        return _encode(json.loads(text, parse_constant=lambda _: None))


__all__ = ["json_text"]
