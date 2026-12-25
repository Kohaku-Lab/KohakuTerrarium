"""The sentences KT itself writes when a tool call fails, in the languages of KT.

``sentences.json`` says how each begins in the tools: ``[key, sentence, values?]``, ``{...}``
stands for what differs, and the first that fits is taken. ``of_drives`` are for the tools of
Drives, whose words another tool may use for something else; ``shapes`` holds the values that
are not just any text, ``end`` where one at the end of a sentence stops. One JSON file per
language has the text of ``chat.said.<key>``. The web page reads the same files
(``features/chat/tools/saidErrors.js``).
"""

import json
import re
from functools import cache
from pathlib import Path
from typing import Any, NamedTuple

_FIELD = re.compile(r"\{(\w+)\}")
_LABEL = re.compile(r"(?:ERROR|Error): ")


class _Sentence(NamedTuple):
    key: str
    values: dict[str, str]
    pattern: re.Pattern


@cache
def _read(name: str) -> dict[str, Any]:
    file = Path(__file__).with_name(f"{name}.json")
    return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}


@cache
def _sentences(part: str) -> tuple[_Sentence, ...]:
    rules = _read("sentences")
    return tuple(_compiled(rules, *row) for row in rules[part])


def _compiled(
    rules: dict[str, Any], key: str, sentence: str, values: dict[str, str] | None = None
) -> _Sentence:
    pieces = _FIELD.split(sentence)
    pattern = ""
    for at, piece in enumerate(pieces):
        if at % 2 == 0:
            pattern += re.escape(piece)
            continue
        of_a_word = piece != "name" or key in rules["of_arguments"]
        shape = rules["shapes"].get(piece) if of_a_word else None
        is_last = at == len(pieces) - 2 and not pieces[-1]
        end = rules["end"] if is_last and shape is None else ""
        pattern += f"(?P<{piece}>{shape or '.+?'}){end}"
    return _Sentence(key, values or {}, re.compile(pattern, re.ASCII))


def said_error(text: str, tool: str, language: str) -> str:
    """What the error ``text`` of ``tool`` says, in ``language``.

    Empty for words of somebody else, and for a language without texts.
    """
    said = _LABEL.sub("", text.strip(), count=1)
    known = _sentences("sentences")
    if tool.startswith("drive_"):
        known = _sentences("of_drives") + known
    for sentence in known:
        if (found := sentence.pattern.match(said)) is not None:
            break
    else:
        return ""
    values = found.groupdict() | sentence.values
    key = sentence.key.replace("{axis}", values.get("axis", ""))
    values["name"] = values.get("names") or values.get("name", "")
    if other := values.get("other"):
        values["name"] += f", {other}"
    words = _read(language).get(f"chat.said.{key}", "")
    return _FIELD.sub(lambda field: values.get(field[1], field[0]), words)


__all__ = ["said_error"]
