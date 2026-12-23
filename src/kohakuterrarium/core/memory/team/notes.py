"""The team notes as one member reads and changes them."""

from collections.abc import Callable
from dataclasses import replace
from typing import Any

from kohakuterrarium.core.memory.ids import split_id
from kohakuterrarium.core.memory.model import TEAM, USER, NoteChange, check_name
from kohakuterrarium.core.memory.shared import Make, SharedNotes
from kohakuterrarium.core.memory.store import NoteConflict, Notes
from kohakuterrarium.core.memory.team.board import TeamBoard
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class TeamNotes(SharedNotes):
    """What the board of the creature's graph says; the graph may change any time.

    ``changed`` records a change this creature or its user made, ``noticed`` only
    shows one of somebody else, and ``name_of`` is what the others call it.
    """

    place_name = TEAM

    def __init__(
        self,
        agent: Any,
        notes: Notes,
        *,
        changed: Callable[[Any, NoteChange], None],
        noticed: Callable[[Any, NoteChange], None],
        name_of: Callable[[Any], str],
    ) -> None:
        super().__init__(agent, notes)
        self._changed = changed
        self._noticed = noticed
        self._name_of = name_of

    @property
    def board(self) -> TeamBoard | None:
        """The notes of the graph the creature is in now, None outside an engine."""
        board = getattr(getattr(self._agent, "environment", None), "team_notes", None)
        return board if board is not None and board.host is not None else None

    def current(self) -> dict[str, NoteChange]:
        return self.board.current() if self.board is not None else {}

    def shared(self) -> bool:
        """Whether others are in the graph, so that a team note reaches somebody."""
        return self.board is not None and self.board.shared()

    def noticed(self, change: NoteChange) -> None:
        self._noticed(self._agent, change)

    def former_name(self, change: NoteChange) -> str:
        """The name the creature read this text under, when it has another one now."""
        mark = split_id(change.id)[1]
        for change_id in self._read_texts():
            _, known, name = split_id(change_id)
            if known == mark and name != change.name:
                return name
        return ""

    def _author(self) -> str:
        return self._name_of(self._agent)

    def _lost(self, name: str, last: str) -> NoteChange:
        newest = self.board.newest(name)
        if newest is None or newest.text is not None:
            return super()._lost(name, last)
        return self._gone(name, newest.by, last)

    async def _change(self, name: str, by: str, make: Make) -> NoteChange | None:
        check_name(name)
        board = self.board
        try:
            change = make(board.current().get(name))
        except NoteConflict as conflict:
            self.mark_read(conflict.current, by)
            raise
        if change is None:
            return None
        if (before := board.newest(name)) is not None:
            change = replace(change, follows=before.id)
        if by != USER:
            self.mark_read(change, by)
        board.put(change, self._agent)
        try:
            self._changed(self._agent, change)
        except Exception as e:  # recording must not lose the note itself
            logger.warning("Note change not recorded", note=name, error=str(e))
        return change
