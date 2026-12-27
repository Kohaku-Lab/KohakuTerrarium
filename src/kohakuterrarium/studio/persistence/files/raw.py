"""The file of a saved session as its user takes it away (blocking)."""

from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from zipfile import ZipFile, ZipInfo

from kohakuterrarium.llm.media.stored import (
    artifacts_folder,
    is_incoming,
)
from kohakuterrarium.session.repair.damage import known_damage, shows_damage
from kohakuterrarium.session.run_sync.leave_out import copy_for_others, discard
from kohakuterrarium.session.vault.read import wal_path
from kohakuterrarium.session.vault.whole import needs_its_log
from kohakuterrarium.studio.persistence.files.known_as import file_name_of, known_as
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.utils.file.beside import read_beside

SESSION_SUFFIX = ".kohakutr"


@dataclass(frozen=True)
class RawFile:
    """What is sent: its name, its bytes, and their number when it is known.

    :meth:`close` ends it, also when not all of it was read.
    """

    name: str
    pieces: Iterator[bytes]
    size: int | None = None
    copy: Path | None = None

    def close(self) -> None:
        self.pieces.close()
        if self.copy is not None:
            discard(self.copy)


def raw_file(path: Path) -> RawFile:
    """The session at ``path`` as one file.

    A sound one is a copy with all that was said, also while it runs. A damaged one is
    the bytes that are there; with a write-ahead log beside it, both in a zip archive.
    """
    copy = _copy_of(path)
    if copy is not None:
        return RawFile(path.name, read_beside(copy), copy.stat().st_size, copy)
    if needs_its_log(path):
        name = f"{normalize_session_stem(path)} (damaged session).zip"
        return RawFile(
            name, _zipped([(one, one.name) for one in (path, wal_path(path))])
        )
    return RawFile(path.name, read_beside(path))


def whole_file(path: Path) -> RawFile:
    """The session at ``path`` to give to somebody, named after its title.

    With pictures or other files beside it, all of it in a zip archive; a damaged one
    is as :func:`raw_file` has it.
    """
    raw = raw_file(path)
    if raw.copy is None:
        return raw
    title = file_name_of(known_as(path)["title"], normalize_session_stem(path))
    files = _files_beside(path)
    if not files:
        return replace(raw, name=f"{title}{SESSION_SUFFIX}")
    raw.pieces.close()
    pieces = _zipped([(raw.copy, path.name), *files])
    return RawFile(f"{title}.zip", pieces, copy=raw.copy)


def _files_beside(path: Path) -> list[tuple[Path, str]]:
    """The pictures and files of a session, each with its place beside the session file."""
    folder = artifacts_folder(path)
    found = sorted(folder.rglob("*")) if folder.is_dir() else []
    return [
        (file, file.relative_to(folder.parent).as_posix())
        for file in found
        if file.is_file() and not is_incoming(file.relative_to(folder).as_posix())
    ]


def _copy_of(path: Path) -> Path | None:
    """A whole copy of the session; None when its file is damaged."""
    if known_damage(path) or not path.stat().st_size:
        return None
    try:
        return copy_for_others(path)
    except Exception as exc:
        if not shows_damage(exc):
            raise
        return None


class _Sink:
    """Takes what an archive writes until it is sent."""

    def __init__(self) -> None:
        self._written = bytearray()

    def write(self, data: bytes) -> int:
        self._written += data
        return len(data)

    def flush(self) -> None:
        pass

    def take(self) -> bytes:
        taken, self._written = bytes(self._written), bytearray()
        return taken


def _zipped(files: list[tuple[Path, str]]) -> Iterator[bytes]:
    """An archive of ``files``, each under the name beside it, piece by piece."""
    sink = _Sink()
    with ZipFile(sink, "w") as archive:
        for file, name in files:
            entry = ZipInfo.from_file(file, name)
            with archive.open(entry, "w", force_zip64=True) as target:
                for piece in read_beside(file):
                    target.write(piece)
                    yield sink.take()
    yield sink.take()


__all__ = ["RawFile", "raw_file", "whole_file"]
