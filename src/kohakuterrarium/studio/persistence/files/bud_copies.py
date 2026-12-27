"""The copies of projects that buds work in, as files on the disk (blocking).

They are Git worktrees below the ``buds`` folder of KT or of an account. One in which a
creature of an open session works is counted, and is not to be deleted.
"""

import os
from collections.abc import Collection, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from kohakuterrarium.session.store.lifecycle.lock import is_being_written
from kohakuterrarium.studio.persistence.files.known_as import known_as
from kohakuterrarium.terrarium.budding.copies import Copy, copies_in
from kohakuterrarium.terrarium.budding.folder import tidy

_AT_ONCE = 4


def _found(places: Sequence[tuple[Path, Path]]) -> dict[str, Copy]:
    """The copies by id; ``places`` are folders of buds, each with that of its sessions."""
    return {
        f"{number}/{one.root.parent.name}/{one.root.name}": one
        for number, (place, sessions) in enumerate(places)
        for one in copies_in(place, [sessions])
    }


def list_bud_copies(places: Sequence[tuple[Path, Path]]) -> dict[str, Any]:
    """``items`` that may be deleted, the largest first, and all copies in ``count`` and
    ``bytes``."""
    found = _found(places)
    with ThreadPoolExecutor(_AT_ONCE) as threads:
        sizes = dict(
            zip(found, threads.map(lambda one: _size(one.root), found.values()))
        )
    items = [
        _describe(id, one, sizes[id]) for id, one in found.items() if not _is_open(one)
    ]
    items.sort(key=lambda item: item["bytes"], reverse=True)
    return {"items": items, "count": len(found), "bytes": sum(sizes.values())}


def delete_bud_copies(
    places: Sequence[tuple[Path, Path]], ids: Collection[str]
) -> list[str]:
    """Delete those of these copies in which nothing is lost; returns the others."""
    chosen = {id: one for id, one in _found(places).items() if id in ids}
    with ThreadPoolExecutor(_AT_ONCE) as threads:
        gone = threads.map(
            lambda one: not _is_open(one) and tidy(one.own, wait=False), chosen.values()
        )
        return [id for id, is_gone in zip(chosen, gone) if not is_gone]


def _is_open(one: Copy) -> bool:
    return one.session is not None and is_being_written(one.session)


def _describe(id: str, one: Copy, size: int) -> dict[str, Any]:
    called = known_as(one.session) if one.session is not None else {}
    return {
        "id": id,
        "path": str(one.root),
        "name": one.root.name,
        "project": Path(one.own.source).name,
        "branch": one.own.branch,
        "bytes": size,
        "made": one.made or None,
        # The saved session that goes on in it, by what a list calls that.
        "session": one.session is not None,
        "title": called.get("title", ""),
    }


def _size(folder: Path) -> int:
    size = 0
    try:
        with os.scandir(folder) as entries:
            for one in entries:
                if one.is_dir(follow_symlinks=False):
                    size += _size(Path(one.path))
                else:
                    size += one.stat(follow_symlinks=False).st_size
    except OSError:
        return size
    return size


__all__ = ["delete_bud_copies", "list_bud_copies"]
