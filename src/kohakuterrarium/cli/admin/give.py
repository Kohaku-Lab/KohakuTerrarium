"""``kt admin users give``: a copy of a session for an account."""

import argparse
import sys
from pathlib import Path

from kohakuterrarium.api.auth.namespace import user_session_dir
from kohakuterrarium.api.given.receiver import folders_of, person_called, tell
from kohakuterrarium.cli.session_file import resolve_session
from kohakuterrarium.errors import KTError
from kohakuterrarium.studio.persistence.giving.copies import give_session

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
    try:
        made = give_session(Path(path), folders_of(user, None), GIVER)
        tell(user, made, GIVER)
    except KTError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"{user.username} has a copy now: {made.title or made.session}")
    print(f"  session: {user_session_dir(user.id) / made.session}")
    print("  The files of its working folder and your keys did not come along.")
    if made.left:
        print(f"  Without these parts, whose code is yours: {', '.join(made.left)}")
    return 0


__all__ = ["give"]
