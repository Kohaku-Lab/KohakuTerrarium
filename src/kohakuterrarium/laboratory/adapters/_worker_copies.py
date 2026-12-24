"""Keep one copy of a session that the controller sent here again and again.

Every resume brings a file with a folder of its own. Once the controller has all of a
copy, the ones before it give up their session file. Their pictures and other files stay
where the history may name them, and share the disk space of the newer copy.
"""

import filecmp
import os
import shutil
from pathlib import Path

from kohakuterrarium.session.files import is_session_database
from kohakuterrarium.session.occupancy.family import acquire_family
from kohakuterrarium.session.resume.staged import (
    mark_sent,
    sent_copies,
    staging_folder_of,
)
from kohakuterrarium.session.store.records.artifacts import was_deleted
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def settle_copy(path: Path, session_id: str) -> None:
    """Note that the controller has all of the copy at ``path``; thin out older ones.

    A file that was not sent here to be resumed is left alone. Requires blocking.
    """
    own = staging_folder_of(path)
    if own is None:
        return
    try:
        older = [one for one in sent_copies(session_id) if one != own]
        mark_sent(own, session_id)
        for folder in older:
            _thin_out(folder, own)
    except Exception as exc:  # noqa: BLE001 - the next return tries it again
        logger.info("an older copy stays", session_id=session_id, error=str(exc))


def _thin_out(folder: Path, newer: Path) -> None:
    """Drop the session in ``folder``, and what ``newer`` has of its artifacts."""
    family = [one for one in folder.iterdir() if is_session_database(one.name)]
    if family:
        lease = acquire_family(family, "delete_transfer")
        try:
            for one in family:
                one.unlink(missing_ok=True)
        finally:
            lease.finish(source_released=True)
    left = False
    for held in folder.glob("*.artifacts"):
        same = newer / held.name
        for file in [one for one in held.rglob("*") if one.is_file()]:
            name = file.relative_to(held).as_posix()
            if was_deleted(same, name):
                file.unlink()
                continue
            left = True
            _share(file, same / name)
    if not left:
        shutil.rmtree(folder, ignore_errors=True)


def _share(file: Path, same: Path) -> None:
    """Have both names stand for one file on the disk where both hold the same."""
    try:
        if file.samefile(same) or not filecmp.cmp(file, same, shallow=False):
            return
        link = file.with_name(f"{file.name}.shared")
        os.link(same, link)
        os.replace(link, file)
    except OSError:
        # It is not there, or this disk has no links: each keeps its own.
        return


__all__ = ["settle_copy"]
