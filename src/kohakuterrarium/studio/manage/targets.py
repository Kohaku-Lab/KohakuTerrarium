"""Find what a manager means by a word: a session, a creature, a channel."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import (
    ConflictError,
    InvalidRequestError,
    NotFoundError,
    SessionDamagedError,
)
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.session.files import lasting_path
from kohakuterrarium.session.machines.holder import TEAM_KEY, is_of_worker
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.resume.opening import once_open
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.manage.afar import link
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.views import (
    Member,
    SessionView,
    meant,
    sessions,
    with_file,
)
from kohakuterrarium.studio.node.sessions.handles import session_listings
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.persistence.viewer.paths import (
    normalize_session_stem,
    resolve_session_path,
)
from kohakuterrarium.terrarium.creature.naming import as_member, root_id


@dataclass(frozen=True)
class Target:
    """A running session, and the creature or channel in it that was named."""

    view: SessionView
    member: Member | None = None
    channel: str = ""


def running(service: Any) -> dict[str, str]:
    """Every session that runs in this engine: id and name."""
    engine = as_engine(service)
    return {one.session_id: one.name for one in session_listings(engine)}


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

    async def resolve(
        self, address: str, views: Sequence[SessionView] | None = None
    ) -> Target:
        """The target of ``address`` in a running session; a saved one is resumed.

        ``views`` are the running sessions where the caller has just asked for them.
        """
        session, rest = split_address(address)
        if views is None:
            views = await sessions(self._service)
        view = meant(views, session)
        if view is None:
            view = await self.bring_back(session)
        if rest.startswith("#"):
            return Target(view, channel=rest[1:])
        return Target(view, view.member(rest) if rest else view.lead)

    async def bring_back(self, name: str) -> SessionView:
        """Resume the saved session ``name``. Two calls at once resume once."""
        async with self._resuming:
            views = await sessions(self._service, sure=True)
            if (view := meant(views, name)) is not None:
                return view
            path = await saved_file(self._reach, name)
            if path is None:
                raise NotFoundError(
                    f"No session is called {name!r}. kt_look shows them all"
                )
            if (view := with_file(views, path)) is not None:
                return view
            if await self._belongs_elsewhere(path):
                engine = as_engine(self._service)
                await link.ask(engine, "resume", link.RESUME_SECONDS, path=str(path))
                views = await sessions(self._service, sure=True)
                view = with_file(views, path) or meant(views, name)
                if view is None:
                    raise ConflictError(f"{name} was resumed, but does not run now")
                return view
            try:
                session = await resume_session(self._service, path)
            except SessionDamagedError:
                raise
            except ConflictError as exc:
                raise ConflictError(f"{name} is open somewhere else: {exc}") from exc
            found = await sessions(self._service, only=[session.session_id])
            return found[0]

    async def _belongs_elsewhere(self, path: Path) -> bool:
        """Whether other machines have a part in this saved session."""
        if not link.reaches_others(as_engine(self._service)):
            return False
        keys = ("on_node", TEAM_KEY)
        meta = await once_open(
            lambda: asyncio.to_thread(read_session_meta, path, keys=keys)
        )
        return is_of_worker(meta) or bool(meta.get(TEAM_KEY))


__all__ = [
    "Target",
    "Targets",
    "main_creature",
    "members",
    "running",
    "saved_file",
    "session_name",
    "session_path",
    "split_address",
]
