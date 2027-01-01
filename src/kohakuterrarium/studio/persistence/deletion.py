"""Delete a saved session, and the copies of it on the machines that ran it.

For as many days as the user set it is only put aside (``recently_deleted/``) and can
come back; then, or at once with 0 days, it goes for good.

The deletion of a copy on another machine is a note in the session folder until
that machine has done it, so it also happens after a restart of this computer.
"""

from collections.abc import Collection, Iterable, Sequence
from dataclasses import asdict, dataclass
from functools import cache
from pathlib import Path
from typing import Any

from kohakuterrarium.laboratory.delivery.shelf import host_line
from kohakuterrarium.llm.media.stored import artifacts_folder
from kohakuterrarium.session.machines.holder import (
    MACHINE_KEYS,
    MIRROR_FOLDER,
    workers_of,
)
from kohakuterrarium.session.path_list import PathList
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.repair.damage import shows_damage
from kohakuterrarium.session.mirror.files import SAVED_PATHS_FILE
from kohakuterrarium.studio.persistence.artifacts.use import (
    count_files,
    has_files,
    is_shared,
    shown_elsewhere,
)
from kohakuterrarium.studio.persistence.deleted import note_deleted
from kohakuterrarium.studio.persistence.recently_deleted.days import days_kept
from kohakuterrarium.studio.persistence.recently_deleted.putting import (
    frees_now,
    put_row,
)
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
)
from kohakuterrarium.studio.persistence.session_index.current import CurrentEntries
from kohakuterrarium.studio.persistence.store import (
    default_session_dir,
    delete_session_files,
    session_targets_of,
)
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.terrarium.budding.copies import births_in, tidy_left
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.disk_room import runs_short

pearls_of_file = deferred("kohakuterrarium.session.pearls.shelf:pearls_of_file")

logger = get_logger(__name__)

_LINE = "deletions"
_PARENTS = "parent_session_ids"


@dataclass(frozen=True)
class WorkerCopy:
    """A session of another machine: the machine and its ids of the session."""

    node: str
    session_ids: tuple[str, ...]
    artifacts: bool = False
    number: int | None = None


@dataclass(frozen=True)
class Deletion:
    """What was deleted, and the copies on other machines that still have to go.

    ``artifacts`` is ``none`` without such files, else ``deleted`` or ``kept``.
    ``desks_left`` counts the desktops that should have gone and did not. ``aside`` is the
    id of a deletion that can be taken back; everything of it is still there, and
    ``frees`` what its end would give when the disk runs short.
    """

    files: tuple[Path, ...]
    artifacts: str
    workers: tuple[WorkerCopy, ...]
    desks_left: int = 0
    aside: str = ""
    frees: int = 0


def describe_deletion(
    session_name: str, session_dir: Path | None = None, *, shared: bool | None = None
) -> dict[str, Any] | None:
    """What deleting a session concerns; ``None`` when there is no such session.

    ``shown_elsewhere`` says that another session may show its files, so they stay;
    ``shared`` gives it when it is known.
    """
    session_dir = session_dir or default_session_dir()
    targets = session_targets_of(session_name, session_dir)
    if not targets:
        return None
    files, size = count_files(targets)
    copies = worker_copies(targets, session_dir)
    nodes = [copy.node for copy in copies]
    if shared is None:
        shared = is_shared(targets) if copies else shown_elsewhere(targets)
    return {
        "files": files,
        "bytes": size,
        "shown_elsewhere": shared,
        "pearls": len(pearls := set().union(*map(_pearl_ids, targets))),
        "pearl_ids": sorted(pearls),
        "node": ", ".join(nodes),
        "nodes": nodes,
        "session_ids": list(copies[0].session_ids) if copies else [],
    }


def joined_into(
    names: Collection[str], session_dir: Path | None = None
) -> dict[str, str]:
    """The sessions that go on in one of ``names`` since they were joined, with what a
    list calls each, and those that were removed from it on other machines, without a
    title. They are deleted with it, else they would be sessions of their own.
    """
    return joined_into_each([(names, session_dir or default_session_dir())])[0]


def joined_into_each(
    rows: Iterable[tuple[Collection[str], Path]],
) -> list[dict[str, str]]:
    """:func:`joined_into` of several rows of the list, each its names and folder."""
    known = cache(CurrentEntries)
    return [known(folder).joined_into(names) for names, folder in rows]


def describe_row(
    names: Sequence[str], session_dir: Path | None = None
) -> dict[str, Any] | None:
    """:func:`describe_deletion` of a row of the list: the sessions ``names``, one team, and
    those joined into them, whose titles are in ``joined``. ``names`` has all that go.
    """
    session_dir = session_dir or default_session_dir()
    joined = joined_into(names, session_dir)
    going = [*names, *joined]
    shared = _shared(going, session_dir)
    about = [describe_deletion(one, session_dir, shared=shared) for one in going]
    if not (found := [one for one in about if one is not None]):
        return None
    pearls = {pearl for one in found for pearl in one["pearl_ids"]}
    nodes = list(dict.fromkeys(node for one in found for node in one["nodes"]))
    return found[0] | {
        "files": sum(one["files"] for one in found),
        "bytes": sum(one["bytes"] for one in found),
        "pearls": len(pearls),
        "pearl_ids": sorted(pearls),
        "node": ", ".join(nodes),
        "nodes": nodes,
        "joined": list(filter(None, joined.values())),
        "names": going,
        "days": days_kept(),
        "frees": frees_now(going, session_dir),
    }


def _shared(names: Sequence[str], session_dir: Path) -> bool | None:
    """Whether a session that is none of these may show their files; None for a single
    one, which is looked at by itself."""
    if len(names) == 1:
        return None
    return is_shared([p for one in names for p in session_targets_of(one, session_dir)])


def session_ids(targets: Collection[Path]) -> set[str]:
    """The ids that the sessions in these files gave themselves.

    Of a damaged file only its name is known.
    """
    return {
        str(_meta(path).get("session_id") or normalize_session_stem(path))
        for path in targets
    }


def _every_id(targets: Collection[Path], copies: Collection[WorkerCopy]) -> set[str]:
    """Every id that something may know the session by.

    With it go those of the sessions that were joined in it, or that it was a part of.
    """
    ids = {one for copy in copies for one in copy.session_ids}
    for path in targets:
        ids.add(normalize_session_stem(path))
        try:
            meta = _meta(path)
        except Exception as exc:  # noqa: BLE001 - its name is known all the same
            logger.info("a deleted session is known by its name only", error=str(exc))
            continue
        ids |= {
            str(one)
            for one in (meta.get("session_id"), *(meta.get(_PARENTS) or ()))
            if one
        }
    return ids


def _meta(path: Path) -> dict[str, Any]:
    """What a session is and was called, and its machines; empty of a damaged file."""
    try:
        return read_session_meta(path, keys=("session_id", _PARENTS, *MACHINE_KEYS))
    except Exception as exc:
        if not shows_damage(exc):
            raise
        return {}


def _workers_with(path: Path, session_dir: Path) -> list[str]:
    """The machines with a copy; of a damaged file those that the session list knows."""
    if meta := _meta(path):
        return workers_of(meta)
    row = get_session_index_default(session_dir).get(path.name) or {}
    return row.get("workers") or [node for node in (row.get("node_id"),) if node]


def _pearl_ids(path: Path) -> set[str]:
    try:
        return {pearl["pearl_id"] for pearl in pearls_of_file(path)}
    except Exception as exc:  # noqa: BLE001 - the count is only shown
        logger.info("pearls not counted", path=str(path), error=str(exc))
        return set()


def worker_copies(targets: Collection[Path], session_dir: Path) -> list[WorkerCopy]:
    """The copies that other machines have of the session with these files.

    The machine that ran it last comes first.
    """
    used = {current_file(path) for path in targets}
    nodes = dict.fromkeys(
        str(one) for path in used for one in _workers_with(path, session_dir)
    )
    if not nodes:
        return []
    mirror = session_dir / MIRROR_FOLDER
    files = {path.resolve() for path in targets}
    ids = {
        session_id
        for session_id, path in PathList(mirror / SAVED_PATHS_FILE).items()
        if path.resolve() in files
    }
    ids |= {normalize_session_stem(p) for p in targets if p.parent.name == mirror.name}
    return [WorkerCopy(node, tuple(sorted(ids))) for node in nodes] if ids else []


def delete_saved(
    session_name: str,
    session_dir: Path | None = None,
    *,
    artifacts: bool = False,
    shared: bool | None = None,
) -> Deletion:
    """Delete the files of a session, and note the copies on other machines.

    With ``artifacts`` its pictures, videos and other files go too, except when
    another saved session may show them, which ``shared`` says when it is known. The
    copies of projects its buds worked in are tidied afterwards, in the background.
    """
    session_dir = session_dir or default_session_dir()
    targets = session_targets_of(session_name, session_dir)
    copies = worker_copies(targets, session_dir) if targets else []
    if artifacts and copies and shared is None:
        shared = is_shared(targets)
    also = artifacts and bool(copies) and not shared
    if targets:
        note_deleted(session_dir, _every_id(targets, copies))
    folders = [folder for p in targets if has_files(folder := artifacts_folder(p))]
    births = [own for path in targets for own in births_in(path)]
    files = delete_session_files(
        session_name, session_dir, artifacts=artifacts, shared=shared
    )
    tidy_left(births, [session_dir])
    left = any(has_files(folder) for folder in folders)
    noted = [
        note_copy(WorkerCopy(copy.node, copy.session_ids, also), session_dir)
        for copy in (copies if files else ())
    ]
    return Deletion(
        tuple(files),
        "none" if not folders else "kept" if left else "deleted",
        tuple(noted),
    )


def delete_row(
    names: Sequence[str],
    session_dir: Path | None = None,
    *,
    artifacts: bool = False,
    for_good: bool = False,
) -> list[Deletion]:
    """Delete all that :func:`describe_row` names: put aside as one for the days that are
    set, with 0 days or ``for_good`` :func:`delete_saved` of each, the first one last.
    """
    session_dir = session_dir or default_session_dir()
    joined = joined_into(names, session_dir)
    going = [*names, *joined]
    if not for_good and days_kept():
        done = put_aside(going, session_dir, joined=joined)
        return [done] if done.aside else []
    shared = _shared(going, session_dir)
    return [
        delete_saved(one, session_dir, artifacts=artifacts, shared=shared)
        for one in reversed(going)
    ]


def put_aside(
    names: Sequence[str], session_dir: Path, *, joined: Collection[str] = ()
) -> Deletion:
    """Put the sessions ``names`` aside as one deletion, the leading one first.

    The copies on other machines stay as they are until it is over.
    """
    targets = {name: session_targets_of(name, session_dir) for name in names}
    every = [path for files in targets.values() for path in files]
    copies = [
        copy
        for files in targets.values()
        if files
        for copy in worker_copies(files, session_dir)
    ]
    ids = _every_id(every, copies)
    rows = [{"node": one.node, "session_ids": list(one.session_ids)} for one in copies]
    put = put_row(names, session_dir, joined=joined, copies=rows, ids=ids)
    if put is None:
        return Deletion((), "none", ())
    entry, files = put
    stay = entry.about["pictures_stay"] and any(
        has_files(artifacts_folder(path)) for path in files
    )
    frees = entry.about["bytes"] if runs_short(session_dir) else 0
    return Deletion(
        tuple(files), "kept" if stay else "none", (), aside=entry.id, frees=frees
    )


def note_copy(copy: WorkerCopy, session_dir: Path) -> WorkerCopy:
    """Note that a machine has to delete its copy, until it has done so."""
    note = asdict(copy)
    del note["number"]
    with host_line(session_dir, _LINE) as notes:
        return WorkerCopy(**note, number=notes.put(note))


def waiting_copies(session_dir: Path, node: str = "") -> list[WorkerCopy]:
    """The copies that still have to be deleted, on ``node`` or on any machine."""
    with host_line(session_dir, _LINE) as notes:
        found = [
            WorkerCopy(
                str(one.message.get("node") or ""),
                tuple(one.message.get("session_ids") or ()),
                bool(one.message.get("artifacts")),
                one.number,
            )
            for one in notes.everything()
        ]
    return [one for one in found if not node or one.node == node]


def copy_deleted(session_dir: Path, copy: WorkerCopy) -> None:
    """Drop the note of a copy that its machine has deleted."""
    if copy.number is not None:
        with host_line(session_dir, _LINE) as notes:
            notes.take_off(copy.number)


__all__ = [
    "Deletion",
    "WorkerCopy",
    "copy_deleted",
    "delete_row",
    "delete_saved",
    "describe_deletion",
    "describe_row",
    "joined_into",
    "joined_into_each",
    "note_copy",
    "put_aside",
    "session_ids",
    "waiting_copies",
    "worker_copies",
]
