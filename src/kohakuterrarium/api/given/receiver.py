"""The person who gets a copy: another account of this server, by its user name."""

from fastapi import HTTPException
from pydantic import BaseModel, Field

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.accounts.users import get_user_by_username, list_users
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.host_paths import HostPaths
from kohakuterrarium.api.auth.namespace import user_config_dir, user_session_dir
from kohakuterrarium.api.caller.account_folder import account_folder
from kohakuterrarium.api.given.inbox import tell_of
from kohakuterrarium.studio.persistence.giving.copies import Copy, Receiver
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
)
from kohakuterrarium.studio.persistence.session_index.refresh import reconcile_guarded
from kohakuterrarium.studio.sessions.giving.reach import Reach


class GiveRequest(BaseModel):
    """``to``: the user name of the person who gets the copy."""

    to: str = Field(..., min_length=1, max_length=64)


class GiveLook(BaseModel):
    """What a giver has to know before: ``outside`` names the pictures and videos that
    go along although they are not from the working folder."""

    outside: list[str]


class GiveAnswer(BaseModel):
    """What was given: ``to`` is how the person writes their name.

    ``left`` names parts of the creatures whose code stayed in the giver's folder, and
    ``pictures`` those that its pearls go without. ``away`` is the machine that has more
    pictures and is not connected, "" for none.
    """

    to: str
    title: str
    left: list[str]
    pictures: list[str]
    away: str


def others(user_id: int) -> list[str]:
    """The names of the other accounts that are in use (requires blocking)."""
    with connection() as conn:
        users = list_users(conn)
    found = [one.username for one in users if one.is_active and one.id != user_id]
    return sorted(found, key=str.casefold)


def person_called(name: str) -> User | None:
    """The account in use called ``name`` (requires blocking)."""
    with connection() as conn:
        user = get_user_by_username(conn, name.strip())
    return user if user is not None and user.is_active else None


def folders_of(user: User, giver: User | None) -> Receiver:
    """Where a copy for ``user`` goes (requires blocking).

    Without a ``giver`` the server gives it.
    """
    work = account_folder(user.id) or user_config_dir(user.id) / "work"
    trusted = giver is None or not giver.limited
    return Receiver(user_session_dir(user.id), work, giver_runs_code=trusted)


async def receiver_of(name: str) -> User:
    """The account called ``name``; 404 when there is none."""
    found = await run_in_io_executor(person_called, name)
    if found is None:
        detail = {
            "error": "no_such_person",
            "username": name.strip(),
            "message": f"nobody on this server is called {name.strip()!r}",
        }
        raise HTTPException(404, detail)
    return found


def tell(user: User, made: Copy, by: str) -> None:
    """Have the lists of ``user`` show the copy, and tell them of it (requires blocking)."""
    folder = user_session_dir(user.id)
    reconcile_guarded(folder, get_session_index_default(folder), full_rescan=False)
    about = {"session": made.session, "title": made.title, "by": by}
    if made.pearl:
        pearl = {"creature": made.creature, "pearl": made.pearl}
        tell_of(user.id, kind="pearl", **about, **pearl)
    else:
        tell_of(user.id, kind="session", **about)


def answer(user: User, made: Copy) -> GiveAnswer:
    """What the giver is told; the name of the copy is the receiver's."""
    left, pictures = list(made.left), list(made.pictures)
    return GiveAnswer(
        to=user.username,
        title=made.title,
        left=left,
        pictures=pictures,
        away=made.away,
    )


def reach_of(paths: HostPaths) -> Reach:
    """What the caller may read of the files that go along with a copy."""
    return Reach(private_closed=not paths.everything, here=paths.places())


__all__ = [
    "GiveAnswer",
    "GiveLook",
    "GiveRequest",
    "answer",
    "folders_of",
    "others",
    "person_called",
    "reach_of",
    "receiver_of",
    "tell",
]
