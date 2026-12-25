"""The tables of KohakuVault, for all of KT: their pickled values run no code."""

from pathlib import Path
from typing import Any

from kohakuvault import KohakuVaultError, KVault, TextVault, Vault, VectorKVault

from kohakuterrarium.session.vault.pickled import guard_library
from kohakuterrarium.utils.file.share import beside_program

guard_library()

_MAPPED_BYTES = 256 << 20


def mapped_bytes(path: str | Path) -> int:
    """How much of the file at ``path`` is read through memory that maps it.

    Reading a mapped page of a drive that is gone ends the process, so it is nothing
    on another drive than the one KT runs from.
    """
    return _MAPPED_BYTES if beside_program(path) else 0


def open_table(path: str | Path, table: str, **options: Any) -> KVault:
    """One table of a file that is used shortly, read without mapping the file."""
    return KVault(str(path), table=table, **{"mmap_size": 0, **options})


__all__ = [
    "KVault",
    "KohakuVaultError",
    "TextVault",
    "Vault",
    "VectorKVault",
    "mapped_bytes",
    "open_table",
]
