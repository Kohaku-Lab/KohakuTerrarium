"""Where in a file something is written."""

import re
import traceback
from collections.abc import Iterator
from pathlib import Path

import yaml

_TOLD_LINE = re.compile(r"\bat line (\d+)")
_QUOTED = re.compile(r"`([^`]+)`|'([^']+)'")
_STEP = re.compile(r"\[(\d+)\]|([^.:\[\]\s]+)")
# A sentence about a config begins with its file, perhaps with those it builds on.
_ABOUT_FILE = re.compile(
    r"(?P<file>.+?\.(?:ya?ml|toml|json))(?:: creature '[^']*')?"
    r"(?: \(builds on (?P<bases>[^)]*)\))?: "
    r"(?P<said>.+)",
    re.S,
)


class Lines:
    """The lines of a YAML or JSON file, by key and by what is written there."""

    def __init__(self, file: Path) -> None:
        try:
            self._root = yaml.compose(file.read_text(encoding="utf-8"))
        except (OSError, ValueError, yaml.YAMLError):
            self._root = None

    def _walk(self, steps: tuple[str | int, ...]) -> Iterator[int]:
        """The line of each of ``steps``, as far as the file has them."""
        node = self._root
        for step in steps:
            if isinstance(node, yaml.MappingNode):
                pairs = {key.value: (key, value) for key, value in node.value}
                if step not in pairs:
                    return
                key, node = pairs[step]
                yield key.start_mark.line + 1
            elif isinstance(node, yaml.SequenceNode):
                if not isinstance(step, int) or step >= len(node.value):
                    return
                node = node.value[step]
                yield node.start_mark.line + 1
            else:
                return

    def at(self, *steps: str | int) -> int:
        """The line of the value below ``steps``, or of the last one that is there."""
        return ([1, *self._walk(steps)])[-1]

    def _written(self) -> Iterator[tuple[str, int]]:
        waiting = [self._root] if self._root is not None else []
        while waiting:
            node = waiting.pop(0)
            if isinstance(node, yaml.ScalarNode):
                yield node.value, node.start_mark.line + 1
            elif isinstance(node, yaml.MappingNode):
                waiting[:0] = [part for pair in node.value for part in pair]
            else:
                waiting[:0] = node.value

    def of(self, sentence: str) -> int | None:
        """The line that ``sentence`` is about: it says so, or names what is there."""
        if told := _TOLD_LINE.search(sentence):
            return int(told[1])
        written = list(self._written())
        for quoted in _QUOTED.finditer(sentence):
            text = quoted[1] or quoted[2]
            steps = tuple(
                int(index) if index else key for index, key in _STEP.findall(text)
            )
            lines = list(self._walk(steps))
            if steps and len(lines) == len(steps):
                return lines[-1]
            for value, line in written:
                if value == text:
                    return line
        for value, line in written:
            name = value[1:].partition("/")[0] if value.startswith("@") else value
            if len(name) > 3 and re.search(
                rf"(?<![\w-]){re.escape(name)}(?![\w-])", sentence
            ):
                return line
        return None


def place_in_code(error: BaseException, root: Path) -> tuple[Path, int] | None:
    """The file and line below ``root`` where ``error`` began."""
    found, seen = None, set()
    cause: BaseException | None = error
    while cause is not None and id(cause) not in seen:
        seen.add(id(cause))
        steps = [
            (frame.filename, frame.lineno)
            for frame in traceback.extract_tb(cause.__traceback__)
        ]
        if isinstance(cause, SyntaxError) and cause.filename:
            steps.append((cause.filename, cause.lineno))
        for name, line in steps:
            file = Path(name)
            if file.is_absolute() and file.resolve().is_relative_to(root.resolve()):
                found = file, line or 1
        cause = cause.__cause__ or cause.__context__
    return found


def about_files(sentence: str) -> tuple[list[Path], str]:
    """The files that ``sentence`` begins with, a config and its bases, and the rest."""
    match = _ABOUT_FILE.match(sentence)
    if match is None or not Path(match["file"]).is_file():
        return [], sentence
    bases = (match["bases"] or "").split(", ")
    files = [match["file"], *(one for one in bases if one and Path(one).is_file())]
    return [Path(one) for one in files], match["said"]


def place_of(sentence: str, files: list[Path]) -> tuple[Path, int]:
    """The first of ``files`` with a line that ``sentence`` is about, else its top."""
    for file in files:
        if line := Lines(file).of(sentence):
            return file, line
    return files[0], 1


__all__ = ["Lines", "about_files", "place_in_code", "place_of"]
