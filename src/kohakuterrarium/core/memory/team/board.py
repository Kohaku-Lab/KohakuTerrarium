"""The notes all creatures of one graph share, and where they are saved."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.memory.model import CHANGED_EVENT, TEAM, NoteChange
from kohakuterrarium.core.memory.team.record import (
    Records,
    TeamRecord,
    join_records,
)
from kohakuterrarium.session.vault.io import read_prefix
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# State rows of a session, one per note; no creature owns them.
ROW_PREFIX = "team_note:"


@dataclass(frozen=True, slots=True)
class TeamHost:
    """What the board asks the engine, and tells it.

    ``agents`` are the members here that read team notes, ``linked`` tells whether the graph goes on
    on another machine, and ``changed`` is called after a change made here.
    """

    agents: Callable[[], list[Any]]
    linked: Callable[[], bool]
    changed: Callable[[], None]


class TeamBoard:
    """The newest record of every note, kept in the session of the graph.

    Without a session the notes live as long as the graph does.
    """

    def __init__(self) -> None:
        self._records: Records = {}
        self._store: Any = None
        self.host: TeamHost | None = None

    # -- reading ---------------------------------------------------------

    def current(self) -> dict[str, NoteChange]:
        """The notes, the oldest change first."""
        changes = [r.change for r in self._records.values()]
        changes.sort(key=lambda change: change.at)
        return {c.name: c for c in changes if c.text is not None}

    def newest(self, name: str) -> NoteChange | None:
        """The newest change of a note, which may be its deletion."""
        record = self._records.get(name)
        return record.change if record is not None else None

    def deleted(self) -> list[NoteChange]:
        """The deletions of the notes that are gone."""
        changes = [record.change for record in self._records.values()]
        return [change for change in changes if change.text is None]

    def was_changed(self, name: str) -> bool:
        """Whether a note said something else before."""
        record = self._records.get(name)
        return record is not None and bool(record.after)

    def rows(self) -> list[dict[str, Any]]:
        """Everything another board needs to :meth:`join` this one."""
        return [record.to_row() for record in self._records.values()]

    def shared(self) -> bool:
        """Whether more than one creature of the graph reads the notes."""
        host = self.host
        return host is not None and (len(host.agents()) > 1 or host.linked())

    # -- changing --------------------------------------------------------

    def put(self, change: NoteChange, author: Any = None) -> None:
        """Take in a change made here; everybody but ``author`` hears of it."""
        before = self._records.get(change.name)
        self._records[change.name] = (
            before.followed_by(change) if before is not None else TeamRecord(change)
        )
        self._save([change.name])
        self._tell([change], author)
        if self.host is not None:
            self.host.changed()

    def join(self, rows: Iterable[Any], *, tell: bool = True) -> bool:
        """Take in the notes of another board; return whether anything changed here."""
        theirs = [record for row in rows if (record := TeamRecord.from_row(row))]
        joined = join_records(self._records, theirs)
        changed = [n for n, record in joined.items() if record != self._records.get(n)]
        told = [
            joined[name].change
            for name in changed
            if name not in self._records
            or joined[name].change != self._records[name].change
        ]
        self._records = joined
        self._save(changed)
        self._tell(told if tell else [])
        return bool(changed)

    def bind(self, store: Any) -> None:
        """Keep the notes in ``store`` from now on, with those it already has."""
        if store is self._store:
            return
        self._store = store
        saved = _saved_rows(store)
        held = {row["note"]: row for row in saved if TeamRecord.from_row(row)}
        self.join(saved, tell=False)
        self._save([n for n, r in self._records.items() if held.get(n) != r.to_row()])

    def _save(self, names: Iterable[str]) -> None:
        rows = [(ROW_PREFIX + name, self._records[name].to_row()) for name in names]
        if self._store is None or getattr(self._store, "_closed", False) or not rows:
            return
        try:
            self._store.state.put_many(rows)
        except Exception as e:  # saving must not lose the note itself
            logger.warning("Team notes not saved", error=str(e), exc_info=True)

    def _tell(self, changes: list[NoteChange], author: Any = None) -> None:
        """Let the clients of the other members read the notes again."""
        if self.host is None or not changes:
            return
        for agent in self.host.agents():
            view = team_of(agent)
            if view is not None and agent is not author:
                view.noticed(changes[-1])


def _saved_rows(store: Any) -> list[Any]:
    return [value for _, value in read_prefix(store.state, ROW_PREFIX)]


def saved_notes(store: Any) -> list[NoteChange]:
    """The team notes that a session has, the oldest change first."""
    records = [r for row in _saved_rows(store) if (r := TeamRecord.from_row(row))]
    changes = [r.change for r in records if r.change.text is not None]
    return sorted(changes, key=lambda change: change.at)


def keep_from_events(store: Any, events: Iterable[Mapping[str, Any]]) -> None:
    """Save the team notes that recorded events tell of, for a copy built from them."""
    rows = [
        event
        for event in events
        if event.get("type") == CHANGED_EVENT and event.get("where") == TEAM
    ]
    if rows:
        board = TeamBoard()
        board.bind(store)
        for row in rows:
            board.join([row])


def team_of(agent: Any) -> Any:
    """The team notes as a running agent knows them, None when its memory is off.

    None as well outside an engine, where there is no team.
    """
    view = getattr(agent, "team_notes", None)
    return view if view is not None and view.board is not None else None
