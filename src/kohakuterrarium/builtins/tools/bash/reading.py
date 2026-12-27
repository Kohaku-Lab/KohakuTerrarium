"""Whether a shell command only lists and reads files, as far as its text says so surely.

What is not known here counts as a change: a redirection, a variable, a program that is not
on the list, an option that writes or starts another program.
"""

import re
from typing import NamedTuple

_SHELLS = ("bash", "sh", "zsh")
# Programs none of whose options writes or starts anything.
_ALWAYS = frozenset(
    {
        *("basename", "cat", "cd", "cmp", "cut", "df", "dirname", "du", "echo"),
        *("egrep", "fgrep", "grep", "head", "ls", "md5sum", "nl", "pwd"),
        *("readlink", "realpath", "sha256sum", "stat", "tail", "wc", "whoami"),
    }
)
# The options of these, by program, that only choose what is read and how it is shown.
_WITH = {
    "find": frozenset(
        {
            *("-a", "-empty", "-iname", "-ipath", "-maxdepth", "-mindepth"),
            *("-mmin", "-mtime", "-name", "-newer", "-not", "-o", "-path"),
            *("-print", "-print0", "-prune", "-regex", "-size", "-type"),
        }
    ),
    "sort": frozenset({"-f", "-h", "-k", "-n", "-r", "-t", "-u", "-V", "-nr", "-rn"}),
    "tree": frozenset({"-a", "-C", "-d", "-f", "-h", "-I", "-L", "-P", "-s"}),
}
_NO_OUTPUT = re.compile(r"[12]?>\s*/dev/null(?=$|[\s;|&])|2>&1(?=$|[\s;|&])")
_NEXT = re.compile(r"&&|\|\||[;|\n]")
# A path that names another computer, which Windows signs in to.
_ELSEWHERE = re.compile(r"(?:^|=|^-\w)(?://|\\\\)")
# Unquoted, these start, expand or redirect something, or leave the end of a word open.
_REFUSED = frozenset("$`<>&(){}!#\\=")
_GLOBS = frozenset("*?[")


class _Word(NamedTuple):
    text: str
    # Whether the shell puts the names of files in its place.
    expands: bool


def only_reads(command: str, shell: str = "bash") -> bool:
    """Whether every part of ``command`` is known to change nothing."""
    if shell not in _SHELLS or not isinstance(command, str):
        return False
    parts = _parts(command.strip())
    return bool(parts) and all(map(_reads, parts))


def _reads(words: list[_Word]) -> bool:
    if not words or any(_ELSEWHERE.search(word.text) for word in words):
        return False
    program, *rest = words
    if program.expands:
        return False
    if program.text in _ALWAYS:
        return True
    known = _WITH.get(program.text)
    if known is None:
        return False
    return not any(
        word.expands or (word.text.startswith(("-", "+")) and word.text not in known)
        for word in rest
    )


def _parts(command: str) -> list[list[_Word]] | None:
    """The words of each program that ``command`` runs; None when that is not sure."""
    parts: list[list[_Word]] = [[]]
    text, expands, open_word = "", False, False
    at = 0
    while at <= len(command):
        sign = command[at : at + 1]
        found = _NEXT.match(command, at)
        silent = None if open_word else _NO_OUTPUT.match(command, at)
        if not sign.strip() or found or silent:
            if open_word:
                parts[-1].append(_Word(text, expands))
            text, expands, open_word = "", False, False
            if found:
                parts.append([])
            at = (found or silent).end() if found or silent else at + 1
            continue
        if sign in "'\"":
            end = command.find(sign, at + 1)
            quoted = command[at + 1 : end]
            if end < 0 or (sign == '"' and not _is_plain(quoted)):
                return None
            text, open_word, at = text + quoted, True, end + 1
            continue
        # A long option may have its value behind the sign.
        if sign in _REFUSED and not (sign == "=" and text.startswith("--")):
            return None
        text, open_word = text + sign, True
        expands = expands or sign in _GLOBS
        at += 1
    if not parts[-1]:
        parts.pop()
    return parts


def _is_plain(quoted: str) -> bool:
    """Whether the shell takes a text in double quotes as it stands."""
    return not re.search(r"[$`!]|\\(?:[\\\n]|$)", quoted)


__all__ = ["only_reads"]
