"""What stands in a skill or command for the words typed behind its name."""

import re
import shlex
from collections.abc import Iterable

# ``!`command` `` or a block that opens with ``` ```! ```: output to put in its place.
_SHELL = re.compile(r"(?:^|(?<=\s))!`[^`\n]+`|^```!", re.MULTILINE)
_UNKNOWN = re.compile(r"\$\{CLAUDE_\w+\}")
_PROMPT = re.compile(r"\$(?:(\$)|([1-9])|([A-Z][A-Z0-9_]*))")
_NAMED = re.compile(r"([A-Z][A-Z0-9_]*)=(.*)", re.DOTALL)

RUN_FIRST = (
    "Where the instructions have !`command`, or a block that begins with ```!, run "
    "that command first and read its output in that place."
)


def words(arguments: str) -> list[str]:
    """The arguments one by one; quotes hold several words together."""
    lexer = shlex.shlex(arguments, posix=True, punctuation_chars=False)
    lexer.whitespace_split = True
    lexer.commenters = lexer.escape = ""
    try:
        return list(lexer)
    except ValueError:
        return arguments.split()


def fill(body: str, arguments: str, names: Iterable[str] = ()) -> str:
    """Put ``arguments`` where a skill of Claude Code has a place for them.

    ``$ARGUMENTS`` is all of them, ``$ARGUMENTS[0]`` and ``$0`` the first, ``$name``
    the one whose place ``name`` has in ``names``. A number without an argument stays
    as it is, and ``\\$1`` is the text ``$1``.
    """
    given = words(arguments)
    named = {name: at for at, name in enumerate(names)}
    either = "".join(f"|({re.escape(name)})\\b" for name in named)
    places = re.compile(rf"(\\)?\$(?:ARGUMENTS\[(\d+)\]|(ARGUMENTS)\b|(\d+)\b{either})")

    def put(found: re.Match[str]) -> str:
        escaped, listed, everything, number, *others = found.groups()
        if escaped:
            return found[0][1:]
        if everything:
            return arguments
        if name := next(filter(None, others), ""):
            return given[named[name]] if named[name] < len(given) else ""
        at = int(listed or number)
        return given[at] if at < len(given) else found[0]

    return places.sub(put, body)


def fill_prompt(body: str, arguments: str) -> str:
    """Put ``arguments`` where a custom prompt of Codex has a place for them.

    ``$1`` is the first, ``$NAME`` what was typed as ``NAME=value``, ``$$`` a dollar.
    """
    given = words(arguments)
    named = dict(found.groups() for one in given if (found := _NAMED.fullmatch(one)))
    others = [one for one in given if not _NAMED.fullmatch(one)]

    def put(found: re.Match[str]) -> str:
        dollar, number, name = found.groups()
        if dollar:
            return "$"
        if number:
            return others[int(number) - 1] if int(number) <= len(others) else ""
        return arguments if name == "ARGUMENTS" else named.get(name, found[0])

    return _PROMPT.sub(put, body)


def remarks(body: str) -> list[str]:
    """What the reader of ``body`` has to do that Claude Code does by itself."""
    said = [RUN_FIRST] if _SHELL.search(body) else []
    if unknown := sorted(set(_UNKNOWN.findall(body))):
        listed = ", ".join(f"`{one}`" for one in unknown)
        said.append(f"{listed} has no value here: use a fitting one of your own.")
    return said


__all__ = ["fill", "fill_prompt", "remarks", "words"]
