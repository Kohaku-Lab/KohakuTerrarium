"""JSON responses whose body is encoded off the event loop."""

import json
from typing import Any

from fastapi.encoders import jsonable_encoder
from fastapi.responses import Response

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.utils.network.json_text import json_text

_encode = json.JSONEncoder(
    ensure_ascii=False, allow_nan=False, separators=(",", ":")
).encode
# Containers this deep are encoded item by item; one encoder call holds the
# interpreter lock from start to end.
_SPLIT_DEPTH = 2
# ``jsonable_encoder`` leaves out keys that start with this.
_DROPPED_KEY = '"_sa'


async def json_response(payload: Any) -> Response:
    """The response FastAPI gives for ``payload`` returned from an unannotated route."""
    body = await run_in_io_executor(encode_body, payload)
    return Response(content=body, media_type="application/json")


def encode_body(payload: Any) -> bytes:
    """Encode ``payload`` as FastAPI answers a route that says it returns a dict.

    NaN and the infinities are ``null``.
    """
    try:
        text = _split_encode(payload, _SPLIT_DEPTH)
        if _DROPPED_KEY not in text:
            return text.encode("utf-8")
    except (TypeError, ValueError):
        # Values JSON has no form for; the converter below knows some of them.
        pass
    return json_text(jsonable_encoder(payload)).encode("utf-8")


def _split_encode(value: Any, depth: int) -> str:
    if depth and type(value) is list:
        return "[" + ",".join(_split_encode(item, depth - 1) for item in value) + "]"
    if depth and type(value) is dict and all(type(key) is str for key in value):
        fields = (
            f"{_encode(k)}:{_split_encode(v, depth - 1)}" for k, v in value.items()
        )
        return "{" + ",".join(fields) + "}"
    return _encode(value)
