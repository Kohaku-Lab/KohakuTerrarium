"""An answer that is read again and again, sent whole only when it is another one."""

import hashlib
from collections.abc import Mapping
from typing import Any

from fastapi import Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse


def answer_if_new(content: Any, asked: Mapping[str, str]) -> Response:
    """``content`` as JSON, or an empty 304 for a client that still has the same.

    ``asked`` are the headers of the request; a browser sends the tag by itself.
    """
    whole = JSONResponse(jsonable_encoder(content))
    digest = hashlib.blake2b(whole.body, digest_size=16).hexdigest()
    headers = {"ETag": f'W/"{digest}"', "Cache-Control": "private, no-cache"}
    if headers["ETag"] in asked.get("if-none-match", ""):
        return Response(status_code=304, headers=headers)
    whole.headers.update(headers)
    return whole
