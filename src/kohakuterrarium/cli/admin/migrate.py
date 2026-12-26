"""``kt admin migrate``: give an account what was there before there were accounts."""

import argparse
import shutil
import sys
from contextlib import ExitStack
from pathlib import Path
from typing import Any

from kohakuterrarium.api.auth.accounts.users import get_user_by_username
from kohakuterrarium.api.auth.carry_over import carried_to
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.namespace import (
    shared_session_dir,
    shared_ui_prefs_path,
    user_session_dir,
    user_ui_prefs_path,
)
from kohakuterrarium.cli.words import say
from kohakuterrarium.session.files import is_session_file_name
from kohakuterrarium.studio.identity.ui_prefs import devices_path
from kohakuterrarium.studio.persistence.files.moved import follow_moved
from kohakuterrarium.studio.persistence.projects.marks import MARKS_KEY
from kohakuterrarium.studio.persistence.projects.store import (
    load_document,
    projects_path,
    update_document,
)
from kohakuterrarium.studio.raising.record import FILE as STUDIO_FILE
from kohakuterrarium.studio.raising.record import Records, studio_folder
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy


def migrate(args: argparse.Namespace) -> int:
    """Move shared UI preferences, projects, sessions and Studio into a user namespace."""
    if not args.from_shared_state:
        print(say("Say where to move from: --from-shared-state"), file=sys.stderr)
        return 2
    with connection() as conn:
        target = get_user_by_username(conn, args.to_user)
        if target is None:
            missing = say("There is no account {name}.", name=args.to_user)
            print(missing, file=sys.stderr)
            return 1

    files, sessions = _shared_files(target.id), _shared_sessions()
    raised = studio_folder(shared_session_dir()) / STUDIO_FILE
    if not files and not sessions and not raised.is_file():
        folder = shared_ui_prefs_path().parent
        print(say("There is nothing to move in {folder}.", folder=folder))
        return 0

    for src, dst in files:
        if src == projects_path() and dst.exists():
            _add_projects(target.id, dry_run=args.dry_run)
        else:
            _move(src.name, src, dst, dry_run=args.dry_run)
    own = user_session_dir(target.id)
    if raised.is_file():
        _add_creatures(raised, own, target.id, dry_run=args.dry_run)
    moved: dict[Path, Path] = {}
    in_use = 0
    try:
        for session in sessions:
            try:
                _move_session(session, own, moved, dry_run=args.dry_run)
            except FileLockBusy:
                in_use += 1
                name = _name_of(session[0])
                print(f"  {say('{name} stays: it is open', name=name)}")
    finally:
        # Also when a later file could not be moved.
        follow_moved(moved)
    if args.dry_run:
        print(say("(only shown, nothing was changed)"))
    if in_use:
        print(
            say(
                "{count} are open in a KT that runs now. Stop it, then run this again "
                "to move the rest.",
                count=in_use,
            )
        )
    return 1 if in_use else 0


def _shared_files(user_id: int) -> list[tuple[Path, Path]]:
    """The shared projects and preferences, and where they go."""
    both = [
        (projects_path(), projects_path(user_id)),
        (shared_ui_prefs_path(), user_ui_prefs_path(user_id)),
        (devices_path(), devices_path(user_id)),
    ]
    return [(src, dst) for src, dst in both if src.is_file()]


def _add_projects(user_id: int, *, dry_run: bool) -> None:
    """Add the shared projects to those the user has saved since."""
    if dry_run:
        _tell("would add {name} to {target}", "projects.json", projects_path(user_id))
        return
    ours = load_document()
    shared = [one for one in ours["projects"] if not one.get("discovered")]
    # What the account has got before and does not have now, it deleted.
    carried = set(carried_to(user_id).get("projects", ()))

    def add(document: dict[str, Any]) -> None:
        since = [one for one in document["projects"] if not one.get("discovered")]
        known = {one["id"] for one in since} | carried
        added = [one for one in shared if one["id"] not in known]
        known |= {one["id"] for one in added}
        found = [one for one in document["projects"] if one["id"] not in known]
        document["projects"] = [*since, *added, *found]
        if marks := ours.get(MARKS_KEY):
            document[MARKS_KEY] = {**marks, **(document.get(MARKS_KEY) or {})}

    update_document(add, user_id=user_id)
    projects_path().unlink()
    _tell("added {name} to {target}", "projects.json", projects_path(user_id))


def _add_creatures(raised: Path, own: Path, user_id: int, *, dry_run: bool) -> None:
    """Add what Studio knows of its creatures to what it knows for the user."""
    target = studio_folder(own) / STUDIO_FILE
    if dry_run:
        _tell("would add {name} to {target}", raised.name, target)
        return
    carried = carried_to(user_id).get("creatures", ())

    def join(ours: dict[str, Any], shared: dict[str, Any]) -> dict[str, Any]:
        added = {key: one for key, one in shared.items() if key not in carried}
        return {**added, **ours}

    Records.at(own).take_over(Records.at(shared_session_dir()), join)
    raised.unlink()
    _tell("added {name} to {target}", raised.name, target)


def _tell(sentence: str, name: str, target: Path) -> None:
    print(f"  {say(sentence, name=name, target=target)}")


def _name_of(path: Path) -> str:
    """The name of the session that a file or a folder of artifacts belongs to."""
    before, is_file, _ending = path.name.partition(".kohakutr")
    return before if is_file else path.stem


def _shared_sessions() -> list[list[Path]]:
    """Everything of each shared session, but for the locks."""
    folder = shared_session_dir()
    found: dict[str, list[Path]] = {}
    for path in sorted(folder.iterdir()) if folder.is_dir() else ():
        if ".kohakutr" not in path.name and path.suffix != ".artifacts":
            continue
        if not path.name.endswith("lock"):
            found.setdefault(_name_of(path), []).append(path)
    return list(found.values())


def _move_session(
    paths: list[Path], own: Path, moved: dict[Path, Path], *, dry_run: bool
) -> None:
    """Move a session with all that belongs to it; ``moved`` learns where its files went.

    One that is open raises ``FileLockBusy``, and one whose file is there already
    stays as it is.
    """
    files = [path for path in paths if is_session_file_name(path.name)]
    if there := next(
        (own / one.name for one in files if (own / one.name).exists()), None
    ):
        _tell("{name} stays: {target} is there already", _name_of(there), there)
        return
    with ExitStack() as locks:
        for file in files if not dry_run else ():
            locks.enter_context(FileLock(f"{file}.lock"))
        for path in paths:
            new = own / path.name
            if _move(path.name, path, new, dry_run=dry_run) and path in files:
                moved[path] = new


def _move(name: str, src: Path, dst: Path, *, dry_run: bool) -> bool:
    """Whether ``src`` was moved to ``dst``; prints what was done."""
    if dst.exists():
        _tell("{name} stays: {target} is there already", name, dst)
    elif dry_run:
        _tell("would move {name} to {target}", name, dst)
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        _tell("moved {name} to {target}", name, dst)
        return True
    return False


__all__ = ["migrate"]
