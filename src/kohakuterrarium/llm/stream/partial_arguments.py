"""Read the text fields of a JSON object that is still being written."""

import json
from json.decoder import scanstring

from kohakuterrarium.llm.openai.sanitize import strip_surrogates

_SPACE = " \t\r\n"
_LONGEST_ESCAPE = len("\\ud83d\\ude00")
_decoder = json.JSONDecoder(strict=False)


def partial_arguments(raw: str) -> dict[str, str]:
    """The top-level string fields of ``raw``, the last one as far as it goes."""
    found: dict[str, str] = {}
    at = _skip(raw, 0, "{")
    while at < len(raw) and raw[at] == '"':
        try:
            key, at = scanstring(raw, at + 1, False)
        except ValueError:
            break
        at = _skip(raw, at, ":")
        if at >= len(raw):
            break
        if raw[at] != '"':
            try:
                _, at = _decoder.raw_decode(raw, at)
            except (ValueError, RecursionError):
                break
        else:
            try:
                value, at = scanstring(raw, at + 1, False)
            except ValueError:
                value, at = _unfinished(raw[at + 1 :]), len(raw)
            found[key] = strip_surrogates(value)
        at = _skip(raw, at, ",")
    return found


def _skip(raw: str, at: int, mark: str) -> int:
    """The position after spaces and one optional ``mark``."""
    while at < len(raw) and raw[at] in _SPACE:
        at += 1
    if at < len(raw) and raw[at] == mark:
        at += 1
        while at < len(raw) and raw[at] in _SPACE:
            at += 1
    return at


def _unfinished(text: str) -> str:
    """The value of a string without its end; an escape cut in two is left out."""
    for cut in range(min(len(text), _LONGEST_ESCAPE) + 1):
        try:
            value, _ = scanstring(text[: len(text) - cut] + '"', 0, False)
        except ValueError:
            continue
        return value
    return ""
