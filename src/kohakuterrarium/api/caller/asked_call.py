"""Which call of a job a request is about, and which piece of its output."""

from typing import Any

from fastapi import Query


def asked_call(
    inside: str = "",
    line: str = "",
    nth: int = Query(default=0, ge=0),
    at: int | None = Query(default=None, ge=0),
) -> dict[str, Any]:
    """The arguments of ``read_call`` and ``call_inside`` (``studio/persistence/viewer/calls.py``)."""
    asked = {"inside": inside, "line": line, "nth": nth, "at": at}
    return {name: value for name, value in asked.items() if value not in ("", None)}


__all__ = ["asked_call"]
