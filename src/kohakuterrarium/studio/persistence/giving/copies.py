"""Copies for the session folder of another person (blocking).

A copy is made whole in a hidden folder beside its place. Nothing stays open between the
two: who gave it keeps the original as it was, and what changes later reaches nobody.
"""

import json
import re
import shutil
import threading
from collections.abc import Iterator, Mapping
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from kohakuterrarium.core.config.foreign.parts import folder_part
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.external.harness import HARNESS_STATE_SUFFIX
from kohakuterrarium.external.unasked import UNASKED_SUFFIX
from kohakuterrarium.session.building import (
    building_name,
    copy_artifacts,
    discard,
    discard_abandoned,
    fold_in,
    place,
)
from kohakuterrarium.session.given import GIVEN_KEY, given_by
from kohakuterrarium.session.machines.holder import MACHINE_KEYS
from kohakuterrarium.session.migrations import path_for_version
from kohakuterrarium.session.pearls.record import EVENT_TYPE, PAGE_RENDERER
from kohakuterrarium.session.own.parts import OWN_PARTS, vouch
from kohakuterrarium.session.repair.damage import damaged_error, shows_damage
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.run_sync.leave_out import copy_for_others
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.session.store.owners import OWNERS_KEY
from kohakuterrarium.llm.media.stored import (
    artifacts_folder,
    is_incoming,
    write_artifact_bytes,
)
from kohakuterrarium.session.store.records.secret_rows import MOVED_KEY, is_secret_row
from kohakuterrarium.session.store.records.state_rows import EMBEDDING_KEY
from kohakuterrarium.session.store.team.steps import CONFIG_PREFIX, is_team_row
from kohakuterrarium.session.store.workspace_move import commit_workspace_move
from kohakuterrarium.session.vault.io import (
    key_text,
    read_prefix,
    scan_keys,
    write_rows,
)
from kohakuterrarium.session.conversation.written_by import sign
from kohakuterrarium.studio.persistence.giving.config import (
    config_for_others,
    without_key_names,
)
from kohakuterrarium.studio.persistence.giving.files import data_with_places
from kohakuterrarium.studio.persistence.files.known_as import title_in
from kohakuterrarium.studio.persistence.viewer.paths import (
    normalize_session_stem,
    resolve_session_path,
)
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.utils.env_interp import KEY_SETTINGS

SESSION_SUFFIX = ".kohakutr"
# The session in the address of an artifact, and the artifact.
_ADDRESS = re.compile(r"/api/sessions/([^/\s\"']+)/artifacts/([^\s\"'<>()\[\]?#\\]+)")
# What the copy does not say: where it is from, whose it was, where it ran, and what its
# giver allowed.
_NOT_FOR_OTHERS = (
    "lineage",
    "converted_from",
    OWNERS_KEY,
    OWN_PARTS,
    MOVED_KEY,
    *MACHINE_KEYS,
)
# The rows of a creature that say nothing about code: its words, counts and model.
_HARMLESS_ROWS = frozenset(
    "notes scratchpad turn_count token_usage snapshot_event_id snapshot_branch "
    "branch_snapshots branch_view cache_key llm_profile model_selection "
    "disabled_tools mcp_switches".split()
)
_placing = threading.Lock()


def addresses_in(text: str) -> set[tuple[str, str]]:
    """The ``(session, artifact)`` of every address of an artifact in ``text``."""
    found = _ADDRESS.findall(text)
    return {(unquote(name), unquote(artifact)) for name, artifact in found}


@dataclass(frozen=True)
class Copy:
    """What was made: its session name, and what did not come along.

    ``left`` names tools and other parts whose code lies in the giver's own folder;
    ``pictures`` those that its pearls name and nobody found; ``away`` is a machine that
    has more of them and is not connected. A copy that is only a pearl says which, and
    of which ``creature``.
    """

    session: str
    title: str
    left: tuple[str, ...] = ()
    pictures: tuple[str, ...] = ()
    away: str = ""
    creature: str = ""
    pearl: str = ""


@dataclass(frozen=True)
class Receiver:
    """The folders of whoever gets a copy.

    ``giver_runs_code`` is False when the giver may run no code here: then nothing in
    the copy can make the receiver run any.
    """

    sessions: Path
    work: Path
    giver_runs_code: bool = True


def give_session(
    source: Path,
    to: Receiver,
    by: str,
    *,
    writer: str = "",
    files: Mapping[str, bytes | Path] | None = None,
    places: Mapping[str, Mapping[str, str]] | None = None,
) -> Copy:
    """Copy the session at ``source`` for ``to``.

    The copy is a session of its own, closed, with the artifacts, and without secrets,
    Drives or who else was in it. What its user wrote has the name ``writer`` there, or
    ``by`` when they are the same. The files of the folder it worked in stay: its
    creatures go on in the work folder of ``to`` and read so. For ``to`` it is a session
    from elsewhere, as one from another computer. Only ``files``, artifacts
    by their names, come along beside its own; ``places`` says for each creature how the
    data of its pages names them.
    """
    source = current_file(source)
    try:
        return _give_session(source, to, by, writer or by, files or {}, places or {})
    except Exception as exc:
        if shows_damage(exc):
            raise damaged_error(source) from exc
        raise


def _give_session(
    source: Path,
    to: Receiver,
    by: str,
    writer: str,
    files: Mapping[str, bytes | Path],
    places: Mapping[str, Mapping[str, str]],
) -> Copy:
    name = normalize_session_stem(source)
    with ExitStack() as cleanup, being_made(to.sessions, name) as made:
        copy = copy_for_others(source)
        cleanup.callback(discard, copy)
        names, turns = _copy_conversation(copy, made, writer, places)
        names.add(artifacts_folder(source).name.removesuffix(".artifacts"))
        given = _make_own(made, given_by(by, "session", names, turns), writer, to)
        beside = Path(f"{made}.coming")
        copy_artifacts(source, made, beside, leave_out=_on_their_way)
        for artifact, content in files.items():
            if isinstance(content, Path):
                content = content.read_bytes()
            write_artifact_bytes(artifacts_folder(made), artifact, content)
        return replace(given, session=put_into(to.sessions, made, name))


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
    copy: Path, made: Path, writer: str, places: Mapping[str, Mapping[str, str]]
) -> tuple[set[str], dict[str, dict[str, Any]]]:
    """Write all that was said in ``copy`` to ``made``, with ``writer`` for the user.

    Returns the sessions its addresses name, and who began the last turns.
    """
    store = SessionStore.open_readonly(copy)
    try:
        last, names = 0, set()
        for _key, event in read_prefix(store.events, what="event to give"):
            last = max(last, int(event.get("event_id") or 0))
            names |= {name for name, _artifact in addresses_in(str(event))}
        if not last:
            raise InvalidRequestError("Nothing was said in this session yet.")
        child = store.fork(str(made), at_event_id=last, moment=float("inf"))
        try:
            if places:
                _name_places(child, places)
            return names, sign(child, writer)
        finally:
            child.close(update_status=False)
    finally:
        store.close(update_status=False)


def _name_places(store: Any, places: Mapping[str, Mapping[str, str]]) -> None:
    """Write the ``places`` of pictures into the data of the pages of each creature."""
    changed = []
    for key, event in read_prefix(store.events, what="page to give"):
        if named := places.get(key_text(key).rpartition(":")[0]):
            if (told := _page_with(event, named)) != event:
                changed.append((key, told))
    write_rows(store.events, changed, what="given page")


def _page_with(event: dict[str, Any], places: Mapping[str, str]) -> dict[str, Any]:
    """``event`` with the ``places``, if it is a version of a page or shows one."""
    match event:
        case {"type": kind, "data": data} if kind == EVENT_TYPE:
            return {**event, "data": data_with_places(data, places)}
        case {
            "type": "widget",
            "renderer": renderer,
            "spec": {"data": data} as spec,
        } if (
            renderer == PAGE_RENDERER
        ):
            told = {**spec, "data": data_with_places(data, places)}
            return {**event, "spec": told}
        case {
            "type": "widget_update",
            "patch": {"spec": {"data": data} as spec} as patch,
        }:
            told = {**spec, "data": data_with_places(data, places)}
            return {**event, "patch": {**patch, "spec": told}}
    return event


def _make_own(made: Path, mark: dict[str, Any], writer: str, to: Receiver) -> Copy:
    """Take out of ``made`` where it came from, and have it work in the folder of ``to``."""
    store = SessionStore(str(made))
    try:
        meta = store.load_meta()
        for key in _NOT_FOR_OTHERS:
            if key in store.meta:
                store.meta.delete(key)
        _change_state(store, harmless=not to.giver_runs_code)
        store.meta[GIVEN_KEY] = mark
        vouch(store, [folder_part(str(to.work))])
        store.meta["last_active"] = datetime.now(timezone.utc).isoformat()
        left = _go_to_work_folder(store, meta, writer, to)
        title = title_in(store)
        store.flush()
        return Copy(made.name, title, tuple(dict.fromkeys(left)))
    finally:
        store.close(update_status=False)


def _go_to_work_folder(
    store: Any, meta: dict[str, Any], writer: str, to: Receiver
) -> list[str]:
    """Change the creatures of ``store`` for ``to``; the parts of them that stay behind."""
    work, left = str(to.work), []

    def theirs(config: dict[str, Any], *refs: Any) -> tuple[dict, str | None]:
        made, ref, behind = config_for_others(
            config, *refs, runs_code_here=to.giver_runs_code
        )
        left.extend(behind)
        return made, ref

    def creature(record: dict[str, Any]) -> dict[str, Any]:
        sources = record.get("source_ref"), record.get("config_ref")
        config, ref = theirs(record.get("config_snapshot") or {}, *sources)
        moved = {"config_snapshot": config, "source_ref": ref, "config_ref": ref}
        return {**record, **moved, "pwd": work}

    updates: dict[str, Any] = {"conversation_open": False, "config_path": ""}
    if snapshot := meta.get("config_snapshot"):
        config, ref = theirs(snapshot, meta.get("config_path"))
        updates |= {"config_snapshot": config, "config_path": ref or ""}
    manifest = meta.get(MANIFEST_KEY)
    records = manifest.get("creatures") or [] if isinstance(manifest, dict) else []
    if records:
        updates[MANIFEST_KEY] = {**manifest, "creatures": [*map(creature, records)]}
    # What stays behind of a creature that left already is not told.
    told = len(left)
    gone = [
        (key, creature(row)) for key, row in read_prefix(store.state, CONFIG_PREFIX)
    ]
    write_rows(store.state, gone, what="config of a creature that left")
    del left[told:]
    before = {one["name"]: str(one.get("pwd") or "") for one in records}
    before = before or dict.fromkeys(
        meta.get("agents") or ["agent"], str(meta.get("pwd") or "")
    )
    notes = {who: _notice(old, work, writer) for who, old in before.items()}
    commit_workspace_move(store, work, updates, notes)
    return left


def _notice(before: str, work: str, writer: str) -> str:
    """What a creature reads of whom it talked to, and of the folder without its files."""
    return (
        "[system] This conversation is a copy that somebody gave the user. What the "
        f"user said above was said by {writer}; from here on you talk with somebody "
        f"else. The files of its folder {before or '(unknown)'} are not here; the "
        f"working folder is now {work}"
    )


def _change_state(store: Any, *, harmless: bool) -> None:
    """Drop what goes on elsewhere and, if ``harmless``, what could run code."""
    for key in scan_keys(store.state):
        name = key_text(key)
        setting = name.rpartition(":")[2]
        if (
            name == EMBEDDING_KEY
            # An agent outside KT goes on with one conversation of its own.
            or setting in (HARNESS_STATE_SUFFIX, UNASKED_SUFFIX)
            or (harmless and setting not in _HARMLESS_ROWS and not is_team_row(name))
        ):
            store.state.delete(key)
        elif is_secret_row(name):
            store.state[key] = _options(store.state[key])
        elif harmless and setting in ("llm_profile", "model_selection"):
            store.state[key] = _without_routes(store.state[key])


def _options(value: Any) -> Any:
    if not isinstance(value, str):
        return without_key_names(value)
    try:
        return json.dumps(without_key_names(json.loads(value)))
    except ValueError:
        return value


def _without_routes(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    return {k: _without_routes(v) for k, v in value.items() if k not in KEY_SETTINGS}


__all__ = [
    "Copy",
    "Receiver",
    "addresses_in",
    "being_made",
    "give_session",
    "put_into",
]
