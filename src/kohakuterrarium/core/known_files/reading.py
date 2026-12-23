"""Find the file paths a message holds, in tool output, arguments and prose.

What is found is text that looks like a path; whether a file is there is asked later.
"""

import json
import re
from collections.abc import Iterator
from typing import Any

from kohakuterrarium.utils.file.listing import unfold

#: Longer text in one message is not read further.
MAX_TEXT = 256 * 1024
_MAX_PATH = 400
# Characters of a sentence that may stand directly before a name in the same script.
_MAX_RUN_ON = 4

# What ends a path in prose; a drive letter keeps its colon.
STOPS = "\\s\"'`<>|*?:;,=()\\[\\]{}→，。、；：！？（）【】《》「」『』“”‘’"
_WORD = re.compile(rf"(?:(?<![^{STOPS}])[A-Za-z]:(?=[\\/]))?[^{STOPS}]+")
_QUOTED = re.compile(r"([\"'`])([^\"'`\n]{3,%d})\1" % _MAX_PATH)
_GREP_LINE = re.compile(r"(.{1,%d}?):\d+: " % _MAX_PATH)
_NOTE = re.compile(r"(?: \[protected\])?(?: - .*)?$")
_BRANCH = re.compile(r"^([│ ]*)[├└]── (.+)$")
_PLAIN_AFTER_NAME = re.compile(r"(\.[A-Za-z0-9]{1,10})[^\x00-\x7f].*$")
_BEFORE_PLAIN = re.compile(r"^[^\x00-\x7f]+(?=[A-Za-z0-9_.~/\\-])")

# Names that are files without an extension.
_WHOLE_NAMES = {"makefile", "dockerfile", "license", "readme", "justfile", "gemfile"}


def looks_like_file(name: str) -> bool:
    """Whether the last part of a path reads as the name of a file."""
    stem, dot, ending = name.rpartition(".")
    if dot:
        return ending.isalnum() and not (ending.isdigit() and stem.isdigit())
    return name.lower() in _WHOLE_NAMES


def spellings(word: str) -> list[str]:
    """``word`` and, for text without spaces between words, the paths inside it."""
    word = word.strip("@").rstrip(".")
    if word.isascii():
        return [word]
    found = [word, _BEFORE_PLAIN.sub("", word)]
    run = next((i for i, c in enumerate(word) if c.isascii()), len(word))
    found += [word[cut:] for cut in range(1, min(run, _MAX_RUN_ON + 1))]
    found += [_PLAIN_AFTER_NAME.sub(r"\1", one) for one in found]
    return list(dict.fromkeys(found))


def words_of(text: str) -> list[str]:
    """The words of ``text`` as paths are written: without quotes and punctuation."""
    return _WORD.findall(text)


def paths_in(text: str) -> Iterator[str]:
    """What looks like the path of a file in ``text``, with a folder before its name."""
    folded: str | None = None
    tree: list[tuple[int, str]] = []
    before = ""
    for line in text[:MAX_TEXT].splitlines():
        if branch := _BRANCH.match(line):
            depth, name = len(branch[1]), _NOTE.sub("", branch[2])
            tree = [one for one in tree if one[0] < depth] or [(-1, before)]
            if name.endswith("/"):
                tree.append((depth, name))
            else:
                yield "".join(part for _, part in tree) + name
            continue
        tree = []
        line = line.strip()
        before = "" if line == "." else line
        if (common := unfold(line)) is not None:
            folded = common
            continue
        if "/" not in line and "\\" not in line:
            continue
        for path in _in_line(line):
            if folded and path.startswith(".../"):
                path = folded + path[4:]
            yield path


def _in_line(line: str) -> Iterator[str]:
    """Paths of one line: all of it, what a match stands behind, and its words."""
    match = _GREP_LINE.match(line)
    whole = match[1] if match else line
    if len(whole) <= _MAX_PATH and _is_path(whole):
        yield whole
        if match is None and whole.isascii() and _WORD.fullmatch(whole):
            return
    if '"' in line or "'" in line or "`" in line:
        for quoted in _QUOTED.finditer(line):
            if " " in quoted[2] and _is_path(quoted[2]):
                yield quoted[2]
    for part in line.split():
        if "/" not in part and "\\" not in part:
            continue
        for word in _WORD.findall(part):
            if len(word) <= _MAX_PATH and not word.startswith("//"):
                yield from (one for one in spellings(word) if _is_path(one))


def _is_path(text: str) -> bool:
    folder, _, name = text.replace("\\", "/").rpartition("/")
    return bool(folder) and looks_like_file(name)


def message_paths(message: Any) -> Iterator[tuple[str, bool]]:
    """The paths of a message, each with whether a tool was called with it."""
    for call in message.tool_calls or ():
        arguments = (call.get("function") or {}).get("arguments")
        try:
            values = json.loads(arguments) if isinstance(arguments, str) else arguments
        except ValueError:
            continue
        for value in _strings(values):
            if len(value) <= _MAX_PATH and "\n" not in value:
                name = value.replace("\\", "/").rpartition("/")[2]
                if looks_like_file(name):
                    yield value, True
                    continue
            yield from ((path, False) for path in paths_in(value))
    if message.role != "system":
        yield from ((path, False) for path in paths_in(message.get_text_content()))


def _strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for one in value.values():
            yield from _strings(one)
    elif isinstance(value, list):
        for one in value:
            yield from _strings(one)


__all__ = [
    "STOPS",
    "looks_like_file",
    "message_paths",
    "paths_in",
    "spellings",
    "words_of",
]
