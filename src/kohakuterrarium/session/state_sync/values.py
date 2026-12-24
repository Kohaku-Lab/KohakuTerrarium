"""The text in which a row of the ``state`` table travels.

It is JSON, and a value that JSON does not have is written as ``{MARK: kind, "of": ...}``.
"""

import base64
import hashlib
import json
from typing import Any

MARK = "__kt_value__"
# A longer text is not sent.
MOST_BYTES = 8 * 1024 * 1024


def to_text(value: Any) -> str:
    """``value`` as ASCII text, the same for equal values.

    Raises ``TypeError`` for one that cannot be sent.
    """
    return _dumps(_plain(value))


def from_text(text: str) -> Any:
    """What :func:`to_text` made ``text`` of."""
    return _value(json.loads(text))


def digest(text: str) -> str:
    """The SHA-256 of a text."""
    return hashlib.sha256(text.encode()).hexdigest()


def _dumps(plain: Any) -> str:
    return json.dumps(plain, sort_keys=True, separators=(",", ":"))


def _plain(value: Any) -> Any:
    match value:
        case None | bool() | int() | float() | str():
            return value
        case list():
            return [_plain(one) for one in value]
        case dict():
            if MARK not in value and all(isinstance(key, str) for key in value):
                return {key: _plain(one) for key, one in value.items()}
            rows = [[_plain(key), _plain(one)] for key, one in value.items()]
            return {MARK: "dict", "of": sorted(rows, key=_dumps)}
        case tuple():
            return {MARK: "tuple", "of": [_plain(one) for one in value]}
        case set() | frozenset():
            rows = sorted((_plain(one) for one in value), key=_dumps)
            return {MARK: type(value).__name__, "of": rows}
        case bytes():
            return {MARK: "bytes", "of": base64.b64encode(value).decode()}
    raise TypeError(f"a {type(value).__name__} cannot be sent")


def _value(plain: Any) -> Any:
    if isinstance(plain, list):
        return [_value(one) for one in plain]
    if not isinstance(plain, dict):
        return plain
    if MARK not in plain:
        return {key: _value(one) for key, one in plain.items()}
    of = plain["of"]
    match plain[MARK]:
        case "dict":
            return {_value(key): _value(one) for key, one in of}
        case "tuple":
            return tuple(_value(one) for one in of)
        case "set":
            return {_value(one) for one in of}
        case "frozenset":
            return frozenset(_value(one) for one in of)
        case "bytes":
            return base64.b64decode(of, validate=True)
    raise ValueError(f"not a value: {plain[MARK]!r}")


__all__ = ["MOST_BYTES", "digest", "from_text", "to_text"]
