"""``kt admin users give``: a copy of a session for an account."""

import argparse
import asyncio
import sys
from pathlib import Path

from kohakuterrarium.api.auth.accounts.first_admin import active_users, first_admin
from kohakuterrarium.api.auth.namespace import user_session_dir
from kohakuterrarium.api.given.receiver import folders_of, person_called, tell
from kohakuterrarium.cli.session_file import resolve_session
from kohakuterrarium.errors import KTError
from kohakuterrarium.studio.persistence.giving.copies import give_session
from kohakuterrarium.studio.sessions.giving.along import files_along_session
from kohakuterrarium.studio.sessions.giving.reach import Reach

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
        reach = Reach(private_closed=False)
        along = asyncio.run(files_along_session(None, path, reach))
        if along.outside:
            names = ", ".join(along.outside)
            print(f"Also goes along, from outside the folder: {names}", flush=True)
        made = give_session(
            path,
            folders_of(user, None),
            GIVER,
            writer=_writer_of(path),
            files=along.files,
            places=along.places,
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
    if along.missing:
        print(f"  Without these pictures of its Pearls: {', '.join(along.missing)}")
    if along.away:
        print(f"  Without the pictures that are on {along.away}.")
    return 0


def _writer_of(path: Path) -> str:
    """The account whose session it is; one of the server is the first administrator's."""
    users = active_users()
    first = first_admin(users)
    folder = path.resolve().parent
    owner = (one for one in users if user_session_dir(one.id).resolve() == folder)
    writer = next(owner, first)
    return writer.username if writer else ""


__all__ = ["give"]
