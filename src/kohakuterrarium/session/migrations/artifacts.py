"""Give a migrated session the artifacts of its source."""

import os
import shutil
from pathlib import Path

from kohakuterrarium.session.store.records.artifacts import artifacts_dir_for


def artifacts_beside(session: Path) -> Path:
    """Where the artifacts of ``session`` are, or would be."""
    return session.parent / f"{session.stem}.artifacts"


def copy_artifacts(source: Path, target: Path, building: Path) -> None:
    """Copy the artifacts of ``source`` to beside ``target`` by way of ``building``.

    Versions that share one directory need no copy, and files that ``target``
    already has are kept.
    """
    origin, into = artifacts_beside(source), artifacts_beside(target)
    if origin == into or not origin.is_dir():
        return
    try:
        shutil.copytree(origin, building)
        artifacts_dir_for(target)
        for folder, _, names in os.walk(building):
            place = into / Path(folder).relative_to(building)
            place.mkdir(parents=True, exist_ok=True)
            for name in names:
                if not (place / name).exists():
                    os.replace(Path(folder) / name, place / name)
    finally:
        shutil.rmtree(building, ignore_errors=True)
