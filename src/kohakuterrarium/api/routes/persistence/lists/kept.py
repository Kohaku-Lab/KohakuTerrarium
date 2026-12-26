"""Which saved sessions somebody keeps for itself, as a Gem and Studio do."""

import os
from collections.abc import Collection, Iterable, Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.session.files import lasting_path, name_with_version, session_key
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.session.vault.read import wal_path
from kohakuterrarium.studio.gems.saved import gems_folder, saved_gems
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.raising.record import WHOSE, Raised, Records, is_team
from kohakuterrarium.studio.sessions.live.tracking import (
    GENERATION,
    STUDIO,
    kept_by,
    kept_files,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.look import file_key, stat_of
from kohakuterrarium.utils.timing.found_at import refused

Generations = deferred("kohakuterrarium.studio.raising.generations:Generations")
names_now = deferred("kohakuterrarium.studio.gems.record.names:names_now")

# What a file said about its start, and the state of the file then.
_read: dict[str, tuple[tuple, Any]] = {}


def _started_by(path: Path, key: str) -> Any:
    """``started_by`` of a session, whose file is opened again only when it changed."""
    state = _state(path)
    known = _read.get(key)
    if known is None or known[0] != state:
        with SessionReadView(current_file(path)) as reader:
            known = state, reader.get("meta", "started_by")
        _read[key] = known
    return known[1]


def _state(path: Path) -> tuple:
    """What the disk tells of the session's file in every format there may be."""
    bare = lasting_path(path)
    newer = range(2, FORMAT_VERSION + 1)
    names = [bare, *(name_with_version(bare, version) for version in newer)]
    return tuple(
        found and (found.st_ino, found.st_size, found.st_mtime_ns)
        for file in map(Path, names)
        for found in (stat_of(file), stat_of(wal_path(file)))
    )


def kept_names(
    session_dir: str | Path, *, but: Collection[str] = ()
) -> dict[str, dict[str, str]]:
    """The saved name of each kept session in the folder, and who keeps it.

    The sessions whose ``session_key`` is in ``but`` are left out unopened.
    """
    names = {
        name: {"kind": STUDIO, "id": folder}
        for name, folder in raised_now(session_dir, but=but).items()
    }
    here = file_key(session_dir)
    for path, by in kept_files():
        key = session_key(path)
        name = normalize_session_stem(path)
        # The records of Studio know a creature by the name it has now.
        if name in names or key in but or os.path.dirname(key) != here:
            continue
        keeper: dict[str, str] | None = by
        try:
            keeper = kept_by(path, _started_by(path, key), key=key)
        except Exception:  # noqa: BLE001 - it is just being loaded, by its keeper
            if any(_state(path)):
                refused(path)
        if keeper is not None:
            names[name] = keeper
    return names


def raised_now(session_dir: str | Path, *, but: Collection[str] = ()) -> dict[str, str]:
    """The sessions in the folder that Studio goes on with, and the creature's folder."""
    return {
        normalize_session_stem(Path(path)): folder
        for path, folder in Records.at(session_dir).sessions().items()
        if session_key(path) not in but
    }


def call_by_creature(session_dir: str | Path, rows: list[dict[str, Any]]) -> None:
    """Call the sessions that Studio keeps by the creature each is about.

    ``kept_by`` gets the folder the creature has now, ``called`` says by which name to
    show the one that speaks there, be it the keeper or the creature itself, and the
    session is called so too unless it was given a title. In one of a comparison
    ``generation`` tells which generation of the creature speaks.
    """
    own = [row for row in rows if (row["kept_by"] or {}).get("kind") == STUDIO]
    if not own:
        return
    records = Records.at(session_dir)
    folders = {
        normalize_session_stem(Path(path)): folder
        for path, folder in records.sessions().items()
    }
    for row in own:
        by, folder = row["kept_by"], folders.get(row["saved_name"])
        if not (folder or by["id"]):
            continue
        raised = records.of(folder) if folder else whose((records,), by["id"], by)
        compared = by.get(GENERATION)
        row["kept_by"] = {"kind": STUDIO, "id": raised.folder}
        if compared:
            row[GENERATION] = Generations(Path(raised.folder)).told(compared)
        if is_team(raised.folder) and len(row["creatures"]) > 1:
            # Each member speaks under its own name.
            row["called"] = {}
            row["title"] = row["title"] or raised.called
            continue
        names = [str(one["name"]) for one in row["creatures"]]
        leads = [one["name"] for one in row["creatures"] if one.get("is_privileged")]
        speaks = next(iter(leads or names), "")
        row["called"] = {speaks: raised.called} if speaks else {}
        if row["title"] in ("", *names):
            row["title"] = raised.called


def call_starters(rows: list[dict[str, Any]], *session_dirs: str | Path) -> None:
    """Name the Gems that started a session as it is called now."""
    if any(row.get("started_by") for row in rows):
        folders = [one for one in session_dirs if saved_gems(gems_folder(Path(one)))]
        now = {k: v for folder in folders for k, v in names_now(folder).items()}
        for row in rows:
            row["started_by"] = now.get(row["started_by"], row["started_by"])


def whose(records: Iterable[Records], folder: str, mark: Mapping[str, str]) -> Raised:
    """Whose session it is that has ``folder`` and the id in ``mark``.

    One that is gone is known by the name it had.
    """
    found = (one.whose(folder, mark.get(WHOSE, "")) for one in records)
    return next(filter(None, found), None) or Raised(folder)


def raised_in(
    made: dict[str, str] | None, now: str | None, records: Iterable[Records]
) -> dict[str, Any] | None:
    """The creature Studio raised in a session: ``creature``, ``folder``, ``part``, ``now``,
    and whether it is a ``team``.

    ``now`` is its folder when Studio goes on with this very session.
    """
    if not made:
        return None
    folder = now or whose(records, made["folder"], made).folder
    told = {"creature": Path(folder).name, "folder": folder, "part": made["part"]}
    return {**told, "now": bool(now), "team": is_team(folder)}


__all__ = [
    "call_by_creature",
    "call_starters",
    "kept_names",
    "raised_in",
    "raised_now",
    "whose",
]
