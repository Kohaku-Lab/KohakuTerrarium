"""The programs and files that a script or a step speaks of."""

import re
from pathlib import PurePosixPath

SHORTEST = 3


def _plain(name: str) -> str:
    return re.sub(r"[\W_]+", "", name.lower())


def names_in(code: str) -> frozenset[str]:
    """The words of a script that can be a program or a file, without folders; a name
    in quotes counts as a whole."""
    quoted = [one or two for one, two in re.findall(r"'([^']+)'|\"([^\"]+)\"", code)]
    # a space in a name on the command line
    single = re.split(r"(?<!\\)[\s'\"`(){}\[\]|;,=&<>]+", code)
    paths = [path.replace("\\ ", " ") for path in (*quoted, *single)]
    names = {_plain(PurePosixPath(path).name.removesuffix(".app")) for path in paths}
    return frozenset(name for name in names if len(name) >= SHORTEST)


def is_named(program: str, names: frozenset[str]) -> bool:
    """Whether one of ``names`` is this app or program."""
    return _plain(PurePosixPath(program).name.removesuffix(".app")) in names
