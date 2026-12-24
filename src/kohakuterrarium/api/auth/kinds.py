"""What an account may do on the host: everything, or only work in some folders.

A ``trusted`` account runs commands, opens the terminal and uses every folder. A
``limited`` one works in its own folder and the ones an administrator names for it,
and neither it nor its creatures run commands.
"""

import json
import re
from collections.abc import Iterable, Sequence
from typing import Literal

from kohakuterrarium.utils.moved import now_at

Kind = Literal["trusted", "limited"]
TRUSTED: Kind = "trusted"
LIMITED: Kind = "limited"
KINDS: tuple[Kind, ...] = (TRUSTED, LIMITED)

HOST = "_host"
_MACHINE_RE = re.compile(r"([^:/\\]+):\s+(.+)", re.DOTALL)


def checked_kind(kind: str) -> Kind:
    """``kind`` itself, or a ``ValueError`` for an unknown one."""
    if kind not in KINDS:
        raise ValueError(f"invalid kind: {kind!r}; expected one of {list(KINDS)}")
    return kind


def split_folder(entry: str) -> tuple[str, str]:
    """``(machine, path)`` of a named folder; ``_host`` is this server.

    ``<machine>: <path>`` names a folder of a connected machine.
    """
    match = _MACHINE_RE.fullmatch(entry.strip())
    return (match[1].strip(), match[2]) if match else (HOST, entry.strip())


def folders_on(folders: Iterable[str], node: str) -> list[str]:
    """The named folders that lie on one machine."""
    return [path for machine, path in map(split_folder, folders) if machine == node]


def machines(folders: Iterable[str]) -> list[str]:
    """The connected machines that have named folders."""
    names = dict.fromkeys(machine for machine, _path in map(split_folder, folders))
    return [name for name in names if name != HOST]


def pack_folders(folders: Sequence[str]) -> str:
    """The named folders as they are stored."""
    return json.dumps(list(folders))


def unpack_folders(stored: str) -> tuple[str, ...]:
    """The inverse of :func:`pack_folders`; those of this server are where they are now."""
    return tuple(
        now_at(entry) if split_folder(entry)[0] == HOST else entry
        for entry in json.loads(stored)
    )


__all__ = [
    "HOST",
    "KINDS",
    "LIMITED",
    "TRUSTED",
    "Kind",
    "checked_kind",
    "folders_on",
    "machines",
    "pack_folders",
    "split_folder",
    "unpack_folders",
]
