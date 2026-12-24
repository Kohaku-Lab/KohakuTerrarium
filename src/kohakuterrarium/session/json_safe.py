"""The form in which saved rows travel between machines."""

import base64
import json
from typing import Any


def json_safe(value: Any) -> Any:
    """Recursively coerce values into wire-safe JSON-compatible forms.

    Bytes use base64 markers, while unsupported objects fall back to ``repr``.
    """
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, bytes):
        return {"__bytes_b64__": base64.b64encode(value).decode("ascii")}
    if isinstance(value, dict):
        return {k: json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    try:
        json.dumps(value)
        return value
    except TypeError:
        return repr(value)


__all__ = ["json_safe"]
