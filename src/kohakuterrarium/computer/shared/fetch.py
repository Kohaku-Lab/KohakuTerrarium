"""Files for a place: as ``utils.fetching``, failing as a place does."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.utils.fetching import files
from kohakuterrarium.utils.fetching.errors import FetchError
from kohakuterrarium.utils.fetching.files import Progress


@contextmanager
def for_a_place() -> Iterator[None]:
    """What cannot be fetched is told as a place that cannot be used."""
    try:
        yield
    except FetchError as exc:
        raise PlaceUnavailableError(str(exc)) from exc


async def fetch_text(url: str) -> str:
    with for_a_place():
        return await files.fetch_text(url)


async def fetch_file(
    url: str, target: Path, checksum: str, progress: Progress = lambda done: None
) -> None:
    with for_a_place():
        await files.fetch_file(url, target, checksum, progress)


def unpack(archive: Path, folder: Path) -> None:
    with for_a_place():
        files.unpack(archive, folder)
