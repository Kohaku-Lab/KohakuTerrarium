"""Find ``kt`` command lines in documentation and example files.

A line can be exempted with the words ``kt-docs: skip``, in a comment at its end
or alone on the line before it. Before a code block, the marker exempts the block.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
MARKER = "kt-docs: skip"

_SHELL_FILES = {".sh", ".ps1", ".service"}
_TEXT_FILES = {".md", ".yaml", ".yml", ".py", ".toml", ".env", *_SHELL_FILES}

_COMMAND = re.compile(
    r"(?<![\w@.~/\\-])(?:[\w./~-]*bin/)?"
    r"(?P<program>kt(?:-ui|-cli|-tui)?|python3? -m kohakuterrarium)(?=[ \t]+[-\w<{\[.@…])"
)
# Where the shell's next command or a redirection begins.
_END = re.compile(
    r"""((?:"[^"]*"|'[^']*'|.)*?)(?=\s+(?:\|\|?|&&?)(?:\s|$)|\s+\d?>|[;)]|$)""",
    re.DOTALL,
)
_REMARK = re.compile(r"""((?:"[^"]*"|'[^']*'|.)*?)(?=\s\#(?:\s|$)|$)""", re.DOTALL)
_SPAN = re.compile(r"(?<!`)`([^`]+)`(?!`)")
_COMMENT = re.compile(r"\s*(?:#+|//|\*)\s*")


@dataclass(frozen=True)
class Command:
    """One command line as written, and where it stands."""

    path: Path
    line: int
    last_line: int
    program: str
    text: str
    complete: bool

    def __str__(self) -> str:
        where = self.path.relative_to(ROOT).as_posix()
        return f"{where}:{self.line}: {self.program} {' '.join(self.text.split())}"


def documents(root: Path = ROOT) -> list[Path]:
    """README files, everything under ``docs/`` and everything under ``examples/``."""
    found = [*root.glob("README*.md")]
    for folder in ("docs", "examples"):
        for path in (root / folder).rglob("*"):
            if path.suffix in _TEXT_FILES or path.name == "Dockerfile":
                found.append(path)
    return sorted(found)


def _in_shell(line: str) -> Iterator[tuple[str, str]]:
    """Commands in a line of shell; of a comment, only one that opens it."""
    line = re.sub(r"\{([^{}]*)\}", lambda m: f"{{{m[1].replace(' ', '')}}}", line)
    if comment := _COMMENT.match(line):
        line = line[comment.end() :]
        if not (match := _COMMAND.match(line)):
            return
    line = _REMARK.match(line)[1]
    match = _COMMAND.match(line) if comment else _COMMAND.search(line)
    while match:
        text = _END.match(line, match.end())
        program = match["program"]
        yield "kt" if program.startswith("python") else program, text[1].strip()
        match = _COMMAND.search(line, max(text.end(), match.end()))


def _blocks(lines: list[str]) -> Iterator[tuple[int, int]]:
    """First and last index of each fenced code block, fences included."""
    start, fence = None, ""
    for index, line in enumerate(lines):
        mark = re.match(r"\s*(?:>\s*)*(?:[-*]\s+)?(```+|~~~+)", line)
        if start is None and mark:
            start, fence = index, mark[1]
        elif start is not None and mark and mark[1].startswith(fence):
            yield start, index
            start = None


def _joined(lines: list[str], first: int, last: int) -> Iterator[tuple[int, int, str]]:
    """Lines ``first``..``last`` with backslash and backtick continuations joined."""
    index = first
    while index <= last:
        begin, text = index, lines[index]
        while re.search(r"\s[\\`]\s*$", text) and index < last:
            index += 1
            text = re.sub(r"\s[\\`]\s*$", " ", text) + lines[index].strip()
        yield begin, index, text
        index += 1


def _spans(lines: list[str], skip: set[int]) -> Iterator[tuple[int, int, str]]:
    """Inline code of the lines outside ``skip``, also when a span wraps."""
    text = "\n".join("" if i in skip else line for i, line in enumerate(lines))
    for paragraph in re.finditer(r"(?:[^\n]*\S[^\n]*\n?)+", text):
        for span in _SPAN.finditer(paragraph[0]):
            at = text.count("\n", 0, paragraph.start() + span.start())
            yield at, at + span[1].count("\n"), re.sub(r"\s*\n\s*", " ", span[1])


def commands(path: Path, text: str) -> Iterator[Command]:
    """Every command line in ``text``, exempted ones included."""
    lines = text.splitlines()
    blocks = [*_blocks(lines)] if path.suffix == ".md" else []
    in_block: set[int] = set()
    for first, last in blocks:
        in_block.update(range(first, last + 1))
        for start, end, line in _joined(lines, first + 1, last - 1):
            for program, words in _in_shell(line):
                yield Command(path, start + 1, end + 1, program, words, True)
    for start, end, span in _spans(lines, in_block):
        for program, words in _in_shell(span):
            yield Command(path, start + 1, end + 1, program, words, False)
    if path.suffix == ".md":
        return
    shell = path.suffix in _SHELL_FILES or path.name == "Dockerfile"
    for start, end, line in _joined(lines, 0, len(lines) - 1):
        opens = _COMMAND.match(_COMMENT.sub("", line, count=1).lstrip())
        for program, words in _in_shell(line) if shell or opens else ():
            yield Command(path, start + 1, end + 1, program, words, True)


def exempted(path: Path, text: str, marker: str = MARKER) -> list[tuple[int, range]]:
    """Each marker's line and the lines it exempts."""
    alone = re.compile(rf"\s*(?:<!--|#|//)\s*{marker}[^\n]*")
    lines = text.splitlines()
    blocks = dict(_blocks(lines)) if path.suffix == ".md" else {}
    found = []
    for index, line in enumerate(lines):
        if marker not in line:
            continue
        first = index + 1 if alone.fullmatch(line) else index
        last = blocks.get(first, first)
        found.append((index + 1, range(first + 1, last + 2)))
    return found
