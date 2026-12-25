"""What a list of steps starts or opens, read from it as the model wrote it."""

import json
import re
from collections.abc import Iterator
from typing import Any

from kohakuterrarium.llm.media.reference import file_reference_path
from kohakuterrarium.utils.steps.words import COMPUTER, WordsError, own_words

_ADDRESS = re.compile(r"(?:https?|wss?|ftp)://|www\.", re.I)
_BASH = "bash"


def reach_of(raw: Any, walled: bool) -> Iterator[tuple[str, Any]]:
    """The programs, addresses and files of the steps, as ``BaseTool.touches`` says them.

    In a ``walled`` place a program sees only what the place gives it, so that a file
    is one of its own; elsewhere it runs on this computer.
    """
    for step in _steps(raw):
        match step.get("do"):
            case "run":
                language = str(step.get("language") or _BASH)
                argv = [language, "-c", str(step.get("code") or "")]
                yield ("program", [_BASH]) if walled else ("command", argv)
            case "open":
                yield from _opened(step, walled)
        yield from reach_of(step.get("steps"), walled)


def _opened(step: dict[str, Any], walled: bool) -> Iterator[tuple[str, Any]]:
    text = str(step.get("text") or "").strip()
    words = [text, *str(step.get("arguments") or "").split()]
    addresses = [word for word in words if _ADDRESS.match(word)]
    yield from (("url", address) for address in addresses)
    if text in addresses:
        return
    if walled:
        yield "program", [_BASH]
        return
    yield "command", [word for word in words if word not in addresses]
    file = file_reference_path(text)
    if file is not None or "/" in text or "\\" in text:
        yield "read", str(file or text)


def _steps(raw: Any) -> list[dict[str, Any]]:
    """The steps that can be read; the faults of others are told when they are done."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return []
    found = []
    for step in raw if isinstance(raw, list) else [raw]:
        if isinstance(step, dict):
            try:
                found.append(own_words(step, COMPUTER))
            except WordsError:
                continue
    return found


__all__ = ["reach_of"]
