"""What pip says of a library that it has replaced by another version."""

import importlib
import importlib.metadata
import re
import shutil
from collections.abc import Iterable
from pathlib import Path

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def drop_replaced(folders: Iterable[Path]) -> None:
    """Keep only the newest record of each library in ``folders`` (blocking).

    pip leaves that of the former version there when it installs with ``--prefix``, and
    whoever asks for the library may be told of the version whose files are gone.
    """
    for folder in folders:
        records: dict[str, list[tuple[int, Path]]] = {}
        for found in folder.glob("*.dist-info"):
            try:
                name = importlib.metadata.PathDistribution(found).metadata["Name"]
                written = (found / "RECORD").stat().st_mtime_ns
            except OSError:
                continue
            if name:
                one = re.sub(r"[-_.]+", "-", name).lower()
                records.setdefault(one, []).append((written, found))
        for known in records.values():
            for _written, former in sorted(known)[:-1]:
                logger.info("Record of a replaced library removed", record=former.name)
                shutil.rmtree(former, ignore_errors=True)
    importlib.invalidate_caches()


__all__ = ["drop_replaced"]
