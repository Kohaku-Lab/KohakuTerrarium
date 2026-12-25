"""The running sessions a manager can reach: on this computer and on other machines."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.session.files import lasting_path, same_session
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.manage.afar import link
from kohakuterrarium.studio.manage.afar.rows import (
    EXCHANGE,
    live_exchanges,
    model_of,
    pearls_of,
    timed,
)
from kohakuterrarium.studio.manage.unattended import asks_first, started_by
from kohakuterrarium.terrarium.creature.times import agent_times
from kohakuterrarium.studio.node.sessions.handles import is_coming, session_listings
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions.live.tracking import STUDIO
from kohakuterrarium.studio.sessions.registry import session_pwd
from kohakuterrarium.terrarium.creature.naming import root_id
from kohakuterrarium.terrarium.graph.identity import creature_name_aliases
from kohakuterrarium.terrarium.creature.screens import screens_of
from kohakuterrarium.terrarium.service.direct import Question, open_questions_of


@dataclass
class Member:
    """A creature of a session; ``creature`` is the live one when it runs here."""

    id: str
    name: str
    graph_id: str
    aliases: Collection[str] = ()
    former_ids: Collection[str] = ()
    privileged: bool = False
    guest: bool = False
    running: bool = True
    turn: dict[str, Any] = field(default_factory=dict)
    # Why its last turn failed.
    problem: str = ""
    screens: Collection[str] = ()
    # When it wakes by itself: ``{id, when, at, prompt}``.
    times: Sequence[dict[str, Any]] = ()
    # As ``provider/name``; empty when it has no name.
    model: str = ""
    # Whether it asks before it changes something; ``None`` when that is not known.
    asks: bool | None = None
    # All it asks, what it stands still for first.
    questions: list[Question] = field(default_factory=list)
    # Empty for this computer.
    machine: str = ""
    away: bool = False
    # The file that holds what a creature of another machine said.
    saved: str = ""
    # Whether a message to it waits until its machine is back.
    waits: bool = False
    creature: Any = None
    kept: list[dict[str, Any]] = field(default_factory=list)
    pearls: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def of(cls, creature: Any) -> "Member":
        return cls(
            id=creature.creature_id,
            name=creature.name,
            graph_id=creature.graph_id,
            aliases=creature_name_aliases(creature),
            former_ids=getattr(creature, "former_ids", ()),
            privileged=bool(creature.is_privileged),
            guest=is_guest(creature),
            running=creature.is_running,
            turn=creature.turn_status() or {},
            problem=creature.turn_problem,
            screens=screens_of(creature.agent),
            times=agent_times(creature.agent),
            model=model_of(creature.agent),
            asks=asks_first(creature),
            questions=open_questions_of(creature),
            creature=creature,
        )

    @classmethod
    def from_row(cls, row: Mapping[str, Any], part: Mapping[str, Any]) -> "Member":
        """A creature of another machine, as :func:`~.afar.rows.member_row` told it."""
        member = cls(
            id=row["id"],
            name=row["name"],
            graph_id=row["graph_id"],
            aliases=row["aliases"],
            former_ids=row["former_ids"],
            privileged=row["privileged"],
            guest=row["guest"],
            running=row["running"],
            turn=row["turn"],
            problem=row.get("problem", ""),
            screens=row.get("screens", ()),
            times=row.get("times", ()),
            model=row.get("model", ""),
            asks=row.get("asks"),
            machine=part["machine"],
            away=part["away"],
            saved=part["path"],
            waits=row.get("waits", False),
            kept=row["exchanges"],
            pearls=row.get("pearls", {}),
        )
        asked = [row["question"]] if row["question"] else []
        for one in row.get("questions", asked):
            choices = tuple(one["choices"])
            question = Question(**{**one, "choices": choices}, creature=member)
            member.questions.append(question)
        return member

    @property
    def question(self) -> Question | None:
        """What it stands still for."""
        return next((one for one in self.questions if one.waits), None)

    def exchanges(self, count: int) -> list[dict[str, Any]]:
        """The last exchanges; of one elsewhere those that were asked for."""
        if self.creature is not None:
            return live_exchanges(self.creature, count)
        return self.kept[-count:]

    async def timed_exchanges(self, count: int) -> list[dict[str, Any]]:
        """The last exchanges, each with the time it began."""
        said = self.exchanges(count)
        if self.creature is not None and self.creature.agent is not None:
            return await timed(self.creature.agent, said)
        return said

    async def made(self) -> dict[str, Any]:
        """Its newest Pearls; of one elsewhere they come with its exchanges."""
        if self.creature is not None and self.creature.agent is not None:
            return await pearls_of(self.creature.agent)
        return self.pearls


@dataclass
class SessionView:
    """A running session, all machines together."""

    # What operations on the session take.
    id: str
    # What it is called in every answer; it holds when it is only saved, too.
    word: str
    title: str
    path: str
    folder: str
    members: list[Member]
    channels: list[str]
    # Its graphs on every machine, and other words that mean it.
    graphs: Collection[str]
    words: Collection[str] = ()
    # Whether a part of it runs, or ran last, on another machine.
    far: bool = False
    # The other machine its folder is on; empty for this computer.
    folder_on: str = ""
    started_by: dict[str, Any] = field(default_factory=dict)
    # The Gems whose own session it is.
    home_of: str = ""

    @property
    def is_studios(self) -> bool:
        """Whether Studio began it, to raise a creature: no work of the user."""
        return self.started_by.get("kind") == STUDIO

    @property
    def machines(self) -> list[str]:
        """The other machines that its creatures are on."""
        return sorted({one.machine for one in self.members if one.machine})

    @property
    def is_away(self) -> bool:
        """Whether nothing of it can be asked now."""
        return bool(self.members) and all(one.away for one in self.members)

    @property
    def lead(self) -> Member:
        """Whom words to the session reach: its root, else its first privileged one."""
        residents = [one for one in self.members if not one.guest]
        if not residents:
            raise NotFoundError(f"Session {self.word} has no creature")
        lead = root_id((one.id, one.name, one.privileged) for one in residents)
        return next((one for one in residents if one.id == lead), residents[0])

    def member(self, name: str) -> Member:
        """The creature called ``name``: as it is shown, by its id or as it was once."""
        shown = [one for one in self.members if one.name == name]
        own = next((one for one in self.members if one.id == name), None)
        gave_up = own is not None and own.name != name and name in own.aliases
        if own is not None and not (gave_up and len(shown) == 1):
            return own
        if shown:
            return shown[0]
        for names in ("aliases", "former_ids"):
            had = [one for one in self.members if name in getattr(one, names)]
            if len(had) == 1:
                return had[0]
        if name == "root" and (lead := self.lead).privileged:
            return lead
        there = ", ".join(one.name for one in self.members)
        raise NotFoundError(f"No creature {name!r} in {self.word}; there are: {there}")

    def is_called(self, word: str) -> bool:
        return word in (self.word, *self.graphs, *self.words)


def running_here(engine: Any, only: Collection[str] = ()) -> dict[str, SessionView]:
    """The sessions of this computer by graph; ``only`` as :func:`sessions` takes it."""
    wanted = {lasting_path(one) for one in only}
    creatures: dict[str, list[Any]] = {}
    for creature in engine.list_creatures():
        creatures.setdefault(creature.graph_id, []).append(creature)
    found = {}
    for listing in session_listings(engine):
        graph_id = listing.session_id
        if is_coming(engine, graph_id):
            continue
        store = engine._session_stores.get(graph_id)
        path = lasting_path(store.path) if store is not None else ""
        if only and graph_id not in only and path not in wanted:
            continue
        found[graph_id] = SessionView(
            id=graph_id,
            word=normalize_session_stem(Path(path)) if path else graph_id,
            title=listing.name,
            path=path,
            folder=session_pwd(engine, graph_id) or "",
            members=list(map(Member.of, creatures.get(graph_id, ()))),
            channels=sorted(engine.get_graph(graph_id).channels),
            graphs=(graph_id,),
            started_by=started_by(store) if store is not None else {},
        )
    return found


def _joined(team: Mapping[str, Any], parts: list[SessionView]) -> SessionView:
    """A session with a part elsewhere, and what of it runs here."""
    members = [member for part in parts for member in part.members]
    channels = {name for part in parts for name in part.channels}
    marks = [part.started_by for part in parts]
    for part in team["parts"]:
        channels.update(part["channels"])
        marks.append(part["started_by"])
        members += (Member.from_row(row, part) for row in part["members"])
    first = parts[0] if parts else None
    away = first is None or not first.folder
    return SessionView(
        id=team["id"],
        word=first.word if first else team["word"],
        title=team["title"],
        path=first.path if first else team["path"],
        folder=team["folder"] if away else first.folder,
        folder_on=team["folder_on"] if away else "",
        members=members,
        channels=sorted(channels),
        graphs=team["graphs"],
        words=[*team["words"], *(part.word for part in parts)],
        far=True,
        started_by=marks[0] if parts else next(filter(None, marks), {}),
    )


async def sessions(
    service: Any,
    *,
    only: Collection[str] = (),
    exchanges: int = 0,
    limit: int = EXCHANGE,
    sure: bool = False,
) -> list[SessionView]:
    """Every running session, or those that ``only`` means: graph ids and file paths.

    Of creatures elsewhere the last ``exchanges`` come along. When nobody can tell what
    other machines run, those here are the answer, or with ``sure`` a ``ConflictError``.
    """
    engine = as_engine(service)
    elsewhere = await link.sessions(
        engine, only=list(only), exchanges=exchanges, limit=limit, sure=sure
    )
    teams = [graph for team in elsewhere for graph in team["here"]]
    here = running_here(engine, only and [*only, *teams])
    joined = []
    for team in elsewhere:
        parts = [here.pop(graph) for graph in team["here"] if graph in here]
        if parts or team["parts"]:
            joined.append(_joined(team, parts))
    return [*here.values(), *joined]


def places_elsewhere(views: Collection[SessionView]) -> list[tuple[str, str]]:
    """Machine and folder of the running sessions that work on other machines."""
    return [(view.folder_on, view.folder) for view in views if view.folder_on]


async def read_again(
    service: Any, view: SessionView, exchanges: int, limit: int = EXCHANGE
) -> SessionView:
    """``view`` with what its creatures said last, also those elsewhere."""
    if not view.far:
        return view
    found = await sessions(
        service, only=view.graphs, exchanges=exchanges, limit=limit, sure=True
    )
    return found[0] if found else view


def meant(views: Collection[SessionView], name: str) -> SessionView | None:
    """The running session called ``name``; an unclear name is refused."""
    for view in views:
        if view.is_called(name):
            return view
    wanted = name.casefold()
    found = [view for view in views if view.title.casefold() == wanted]
    if len(found) > 1:
        raise InvalidRequestError(
            f"{len(found)} sessions are called {name!r}, name one by id: "
            + ", ".join(view.word for view in found)
        )
    if found:
        return found[0]
    return next(
        (view for view in views if any(one.id == name for one in view.members)), None
    )


async def find_running(service: Any, name: str) -> SessionView | None:
    """The running session called ``name``, on any machine.

    When it is not here and nobody can tell what other machines run, that is raised.
    """
    found = meant(await sessions(service), name)
    if found is None and link.reaches_others(as_engine(service)):
        found = meant(await sessions(service, sure=True), name)
    return found


def with_file(views: Collection[SessionView], path: str | Path) -> SessionView | None:
    """The running session of a saved file."""
    stem = normalize_session_stem(Path(path))
    for view in views:
        if view.path and same_session(view.path, path):
            return view
        if view.far and view.is_called(stem):
            return view
    return None


__all__ = [
    "Member",
    "SessionView",
    "find_running",
    "meant",
    "places_elsewhere",
    "read_again",
    "running_here",
    "sessions",
    "with_file",
]
