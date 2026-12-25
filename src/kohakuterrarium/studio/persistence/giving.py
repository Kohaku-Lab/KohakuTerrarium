"""Copies for the session folder of another person (blocking).

A copy is made whole in a hidden folder beside its place. Nothing stays open between the
two: who gave it keeps the original as it was, and what changes later reaches nobody.
"""

import re
import shutil
import threading
from collections.abc import Callable, Iterator, Mapping
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from kohakuterrarium.errors import InvalidRequestError, WorkspaceMoveError
from kohakuterrarium.session.building import (
    building_name,
    copy_artifacts,
    discard,
    discard_abandoned,
    fold_in,
    place,
)
from kohakuterrarium.session.given import GIVEN_KEY, given_by
from kohakuterrarium.session.machines.holder import MACHINE_KEYS, is_of_worker
from kohakuterrarium.session.migrations import path_for_version
from kohakuterrarium.session.repair.damage import damaged_error, shows_damage
from kohakuterrarium.session.resume.target import current_file
from kohakuterrarium.session.run_sync.leave_out import copy_for_others
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.session.store.owners import OWNERS_KEY
from kohakuterrarium.session.store.records.artifacts import (
    artifacts_folder,
    is_incoming,
)
from kohakuterrarium.session.written_by import sign
from kohakuterrarium.studio.persistence.viewer.paths import (
    normalize_session_stem,
    resolve_session_path,
)
from kohakuterrarium.terrarium.resume.workspace_move import move_saved
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

SESSION_SUFFIX = ".kohakutr"
# The session in the address of an artifact, and the artifact.
_ADDRESS = re.compile(r"/api/sessions/([^/\s\"']+)/artifacts/([^\s\"'<>()\[\]?#\\]+)")
_placing = threading.Lock()


def addresses_in(text: str) -> set[tuple[str, str]]:
    """The ``(session, artifact)`` of every address of an artifact in ``text``."""
    found = _ADDRESS.findall(text)
    return {(unquote(name), unquote(artifact)) for name, artifact in found}


def give_session(
    source: Path,
    folder: Path,
    by: str,
    work_in: Callable[[str], str],
    along: Mapping[str, Path | bytes],
) -> str:
    """Copy the session at ``source`` into ``folder`` and return the name it has there.

    The copy is a session of its own, closed, with the artifacts, and without secrets,
    Drives or who else was in it. ``work_in`` turns the folder it worked in, "" for one of
    another machine, into the one it goes on in. ``along`` are files that become artifacts
    of the copy, by their names.
    """
    source = current_file(source)
    try:
        return _give_session(source, folder, by, work_in, along)
    except Exception as exc:
        if shows_damage(exc):
            raise damaged_error(source) from exc
        raise


def _give_session(
    source: Path,
    folder: Path,
    by: str,
    work_in: Callable[[str], str],
    along: Mapping[str, Path | bytes],
) -> str:
    name = normalize_session_stem(source)
    with ExitStack() as cleanup, being_made(folder, name) as made:
        copy = copy_for_others(source)
        cleanup.callback(discard, copy)
        names, turns = _copy_conversation(copy, made, by)
        names.add(artifacts_folder(source).name.removesuffix(".artifacts"))
        _make_own(made, given_by(by, "session", names, turns), work_in)
        beside = Path(f"{made}.coming")
        copy_artifacts(source, made, beside, leave_out=_on_their_way)
        _keep(artifacts_folder(made), along)
        return put_into(folder, made, name)


def _keep(folder: Path, files: Mapping[str, Path | bytes]) -> None:
    for name, content in files.items():
        into = folder / name
        into.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, Path):
            shutil.copyfile(content, into)
        else:
            into.write_bytes(content)


@contextmanager
def being_made(folder: Path, name: str) -> Iterator[Path]:
    """The file for a new session in a hidden folder below ``folder``, gone at the end."""
    folder.mkdir(parents=True, exist_ok=True)
    target = _file_named(folder, name)
    discard_abandoned(target, held=False)
    room = building_name(target)
    room.mkdir()
    try:
        yield room / target.name
    finally:
        shutil.rmtree(room, ignore_errors=True)


def put_into(folder: Path, made: Path, name: str) -> str:
    """Place the closed session ``made`` in ``folder``, under ``name`` or one like it."""
    fold_in(made)
    with _placing:
        free = _free_name(folder, name)
        target = _file_named(folder, free)
        files = artifacts_folder(made)
        if files.is_dir():
            files.rename(artifacts_folder(target))
        place(made, target)
    return free


def _file_named(folder: Path, name: str) -> Path:
    return path_for_version(folder / f"{name}{SESSION_SUFFIX}", FORMAT_VERSION)


def _free_name(folder: Path, name: str) -> str:
    """``name``, or with a number when a session or the files of a deleted one have it."""
    free, number = name, 1
    while (
        resolve_session_path(free, folder, partial=False) is not None
        or (folder / f"{free}{SESSION_SUFFIX}").exists()
        or artifacts_folder(_file_named(folder, free)).exists()
    ):
        number += 1
        free = f"{name}-{number}"
    return free


def _on_their_way(_folder: str, names: list[str]) -> set[str]:
    return {name for name in names if is_incoming(name)}


def _copy_conversation(
    copy: Path, made: Path, by: str
) -> tuple[set[str], dict[str, int]]:
    """Write all that was said in ``copy`` to ``made``, what its user said as words of ``by``.

    Returns the sessions its addresses name, and the last turn of that user with each
    creature.
    """
    store = SessionStore.open_readonly(copy)
    try:
        last, names = 0, set()
        for _key, event in store.get_all_events():
            last = max(last, int(event.get("event_id") or 0))
            names |= {name for name, _artifact in addresses_in(str(event))}
        if not last:
            raise InvalidRequestError("Nothing was said in this session yet.")
        child = store.fork(str(made), at_event_id=last)
        try:
            return names, sign(child, by)
        finally:
            child.close(update_status=False)
    finally:
        store.close(update_status=False)


def _make_own(made: Path, mark: dict[str, Any], work_in: Callable[[str], str]) -> None:
    """Take out of ``made`` where it came from, and have it work where its owner may."""
    store = SessionStore(str(made))
    try:
        elsewhere = is_of_worker(store.meta)
        worked_in = "" if elsewhere else str(store.meta.get("pwd") or "")
        for key in ("lineage", OWNERS_KEY, *MACHINE_KEYS):
            if key in store.meta:
                store.meta.delete(key)
        store.meta[GIVEN_KEY] = mark
        store.meta["conversation_open"] = False
        store.meta["last_active"] = datetime.now(timezone.utc).isoformat()
        works_in = work_in(worked_in)
        if works_in != worked_in:
            try:
                move_saved(store, works_in)
            except WorkspaceMoveError as exc:
                # Its owner chooses a folder when it goes on.
                logger.info("The copy keeps its folder", reason=exc.code)
        store.flush()
    finally:
        store.close(update_status=False)


__all__ = ["addresses_in", "being_made", "give_session", "put_into"]
