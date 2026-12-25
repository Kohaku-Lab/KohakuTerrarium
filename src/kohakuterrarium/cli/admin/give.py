"""``kt admin users give``: a copy of a session for an account."""

import argparse
import asyncio
import sys
from functools import partial
from pathlib import Path

from kohakuterrarium.api.auth.first_admin import active_users, first_admin
from kohakuterrarium.api.auth.namespace import user_session_dir
from kohakuterrarium.api.given.receiver import folders_of, person_called, tell
from kohakuterrarium.cli.session_file import resolve_session
from kohakuterrarium.errors import KTError
from kohakuterrarium.studio.attach.workspace.source import FileSource, file_here
from kohakuterrarium.studio.persistence.giving.copies import give_session
from kohakuterrarium.studio.persistence.giving.files import kept_file, place_below
from kohakuterrarium.studio.persistence.saved_folders import saved_folder_of
from kohakuterrarium.studio.sessions.pearls.copies import owner_of
from kohakuterrarium.studio.sessions.pearls.shown import shown_in_session

GIVER = "KT"


def give(args: argparse.Namespace) -> int:
    """Copy a session of this computer into the folder of the account and tell it."""
    user = person_called(args.username)
    if user is None:
        print(f"user not found: {args.username}", file=sys.stderr)
        return 1
    path = resolve_session(args.session, elsewhere=True)
    if path is None:
        print(f"session not found: {args.session}", file=sys.stderr)
        return 1
    path = Path(path)
    try:
        shown = asyncio.run(shown_in_session(path, partial(_file_of, path)))
        made = give_session(
            path,
            folders_of(user, None),
            GIVER,
            writer=_writer_of(path),
            files=shown.files,
        )
        tell(user, made, GIVER)
    except KTError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"{user.username} has a copy now: {made.title or made.session}")
    print(f"  session: {user_session_dir(user.id) / made.session}")
    print("  The files of its working folder and your keys did not come along.")
    if made.left:
        print(f"  Without these parts, whose code is yours: {', '.join(made.left)}")
    if shown.missing:
        print(f"  Without these pictures of its Pearls: {', '.join(shown.missing)}")
    return 0


def _writer_of(path: Path) -> str:
    """The account whose session it is; one of the server is the first administrator's."""
    users = active_users()
    first = first_admin(users)
    folder = path.resolve().parent
    owner = (one for one in users if user_session_dir(one.id).resolve() == folder)
    writer = next(owner, first)
    return writer.username if writer else ""


async def _file_of(
    path: Path, creature: str, name: str
) -> tuple[str, FileSource] | None:
    """A picture of the folder that ``creature`` worked in on this computer."""
    folder = "" if owner_of(path) else saved_folder_of(path, creature)
    place = place_below(folder, name)
    file = Path(folder, place) if folder and place else None
    if file is None or not file.is_file():
        file = kept_file(path, creature, name)
    return file and (place_below("", name) or place, file_here(file))


__all__ = ["give"]
