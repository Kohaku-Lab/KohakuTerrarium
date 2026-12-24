"""Find what a manager means by a word: a session, a creature, a channel."""

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import (
    ConflictError,
    InvalidRequestError,
    NotFoundError,
)
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.session.files import lasting_path, same_session
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.persistence.resume import resume_session
from kohakuterrarium.studio.persistence.viewer.paths import (
    normalize_session_stem,
    resolve_session_path,
)
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.node.find import find_addressed
from kohakuterrarium.terrarium.creature.naming import as_member, root_id


@dataclass(frozen=True)
class Target:
    """A running session, and the creature or channel in it that was named."""

    session_id: str
    # What the session is called in every answer; see :func:`session_name`.
    name: str = ""
    creature: Any = None
    channel: str = ""


def running(service: Any) -> dict[str, str]:
    """Every running session of this engine: id and name."""
    return {s.session_id: s.name for s in lifecycle.list_sessions(service)}


def session_path(service: Any, session_id: str) -> str:
    """The lasting path of a running session's file; empty when it has none."""
    store = as_engine(service)._session_stores.get(session_id)
    return lasting_path(store.path) if store is not None else ""


def session_name(service: Any, session_id: str) -> str:
    """The word for a session that holds while it runs and when it is only saved."""
    path = session_path(service, session_id)
    return normalize_session_stem(Path(path)) if path else session_id


def members(service: Any, session_id: str) -> list[Any]:
    """The creatures of a running session, in the order they joined."""
    engine = as_engine(service)
    return [
        creature
        for creature in engine.list_creatures()
        if creature.graph_id == session_id
    ]


def residents(service: Any, session_id: str) -> list[Any]:
    """:func:`members` without the agents from outside KT."""
    return [c for c in members(service, session_id) if not is_guest(c)]


def main_creature(service: Any, session_id: str) -> Any:
    """Whom words to a session reach: its root, else its first privileged creature."""
    creatures = residents(service, session_id)
    if not creatures:
        raise NotFoundError(f"Session {session_id} has no creature")
    lead = root_id(as_member(c) for c in creatures)
    return next((c for c in creatures if c.creature_id == lead), creatures[0])


def find_running(service: Any, name: str) -> str | None:
    """The id of the running session called ``name``; an unclear name is refused."""
    sessions = running(service)
    if name in sessions:
        return name
    for session_id in sessions:
        if session_name(service, session_id) == name:
            return session_id
    wanted = name.casefold()
    found = [sid for sid, shown in sessions.items() if shown.casefold() == wanted]
    if len(found) > 1:
        raise InvalidRequestError(
            f"{len(found)} sessions are called {name!r}, name one by id: "
            + ", ".join(session_name(service, sid) for sid in found)
        )
    if found:
        return found[0]
    creature = as_engine(service)._creatures.get(name)
    return creature.graph_id if creature is not None else None


def split_address(text: str) -> tuple[str, str]:
    """``session/creature`` and ``session/#channel`` as their two parts."""
    session, _, rest = text.strip().partition("/")
    if not session:
        raise InvalidRequestError("Name a session")
    return session, rest


async def saved_file(reach: Reach, name: str) -> Path | None:
    """The file of the saved session with exactly that name."""
    if ":" in name:
        return None
    for folder in reach.session_dirs:
        path = await asyncio.to_thread(
            resolve_session_path, name, folder, partial=False
        )
        if path is not None:
            return path
    return None


class Targets:
    """Resolve addresses, bringing a saved session back when it is needed."""

    def __init__(self, service: Any, reach: Reach) -> None:
        self._service = service
        self._reach = reach
        self._resuming = asyncio.Lock()

    async def resolve(self, address: str) -> Target:
        """The target of ``address`` in a running session; a saved one is resumed."""
        session, rest = split_address(address)
        session_id = find_running(self._service, session)
        if session_id is None:
            session_id = await self.bring_back(session)
        shown = session_name(self._service, session_id)
        if rest.startswith("#"):
            return Target(session_id, shown, channel=rest[1:])
        if not rest:
            return Target(session_id, shown, main_creature(self._service, session_id))
        try:
            creature = find_addressed(self._service, session_id, rest)
        except KeyError as exc:
            names = ", ".join(c.name for c in members(self._service, session_id))
            raise NotFoundError(
                f"No creature {rest!r} in {shown}; there are: {names}"
            ) from exc
        return Target(session_id, shown, creature)

    async def bring_back(self, name: str) -> str:
        """Resume the saved session ``name``; its id. Two calls at once resume once."""
        async with self._resuming:
            session_id = find_running(self._service, name)
            if session_id is not None:
                return session_id
            path = await saved_file(self._reach, name)
            if path is None:
                raise NotFoundError(
                    f"No session is called {name!r}. kt_look shows them all"
                )
            for running_id in running(self._service):
                if same_session(session_path(self._service, running_id) or ".", path):
                    return running_id
            try:
                session = await resume_session(self._service, path)
            except ConflictError as exc:
                raise ConflictError(f"{name} is open somewhere else: {exc}") from exc
            return session.session_id


__all__ = [
    "Target",
    "Targets",
    "find_running",
    "main_creature",
    "members",
    "running",
    "saved_file",
    "session_name",
    "session_path",
    "split_address",
]
