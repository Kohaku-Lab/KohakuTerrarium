"""The form an answer has to have: how it is asked for, and how it is read."""

import json
import re
from collections.abc import Iterator
from typing import Any, get_origin

from pydantic import TypeAdapter, ValidationError

_FENCED = re.compile(r"```[\w-]*\n(.*?)```", re.DOTALL)
_MOST_FAULTS = 10


class AnswerForm:
    """A type an answer is read as: a pydantic model or anything pydantic can check."""

    def __init__(self, kind: Any) -> None:
        self._adapter = TypeAdapter(kind)
        plain = isinstance(kind, type) and get_origin(kind) is None
        self.name = kind.__name__ if plain else str(kind)

    def asked_with(self, message: str) -> str:
        schema = json.dumps(self._adapter.json_schema(), ensure_ascii=False)
        return (
            f"{message}\n\nAnswer with JSON only and nothing around it. "
            f"It has to fit this JSON Schema:\n{schema}"
        )

    def asked_again(self, fault: ValueError) -> str:
        return (
            f"Your answer cannot be used: {fault}\n\n"
            "Answer once more, with JSON only, in the form that was asked for."
        )

    def read(self, text: str) -> Any:
        """The answer in ``text``, which may have a code fence or words around it.

        Raises ``ValueError`` with what is wrong, in words for a model.
        """
        fault = None
        for part in _parts(text):
            try:
                return self._adapter.validate_json(part)
            except ValidationError as exc:
                found = exc.errors(include_url=False)
                if fault is None and found[0]["type"] != "json_invalid":
                    fault = _in_words(found)
        try:
            return self._adapter.validate_python(text)
        except ValidationError:
            raise ValueError(fault or "it is not valid JSON") from None


def _parts(text: str) -> Iterator[str]:
    """``text`` and the parts of it that may be the JSON, the likeliest first."""
    yield text
    yield from _FENCED.findall(text)
    spans = [(text.find(a), text.rfind(b) + 1) for a, b in ("{}", "[]")]
    yield from (text[a:b] for a, b in sorted(spans) if 0 <= a < b)


def _in_words(faults: list[Any]) -> str:
    said = []
    for fault in faults[:_MOST_FAULTS]:
        place = ".".join(str(part) for part in fault["loc"])
        said.append(f"{place}: {fault['msg']}" if place else fault["msg"])
    return "; ".join(said)
