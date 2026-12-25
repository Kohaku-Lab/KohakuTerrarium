"""The notes of one session: every change, folded for the branch that is live."""

import time
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass
from typing import Any
from weakref import ref

from kohakuterrarium.core.memory.model import (
    CODE,
    CREATURE,
    EARLIER,
    SESSION,
    USER,
    NoteChange,
    Pair,
    check_name,
)
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.secrets import find_secret, mask_secrets

logger = get_logger(__name__)

# Tools whose result is text written outside this machine.
OUTSIDE_TOOLS = frozenset({"web_fetch", "web_search", "mcp_call", "mcp_read_resource"})
OUTSIDE_PREFIX = "browser_"
# How many changes of files are known, the newest ones.
_FILES_KNOWN = 200
_TOLD = "told:"


def replace_once(note: NoteChange, old: str, new: str) -> str:
    """The text of ``note`` with the one occurrence of ``old`` replaced.

    Raises ``ValueError`` when there is none or more than one.
    """
    found = note.text.count(old) if old else 0
    if found != 1:
        problem = "is not in" if not found else f"is {found} times in"
        raise ValueError(f"The old text {problem} the note, which says:\n{note.text}")
    return note.text.replace(old, new)


class NoteConflict(Exception):
    """The writer has not seen what the note says now, which is ``current``.

    ``was_read`` says whether the writer has read an earlier text of it.
    """

    def __init__(self, current: NoteChange, was_read: bool = True) -> None:
        super().__init__(f"Note '{current.name}' was changed since you last saw it")
        self.current = current
        self.was_read = was_read


@dataclass(frozen=True, slots=True)
class FileChanged:
    """A file the creature, or a sub-agent of it, changed in a turn."""

    path: str
    turn: int
    branch: int
    at: float


@dataclass(frozen=True, slots=True)
class NotesHost:
    """How notes ask an agent about its conversation and tell it about changes.

    ``path`` gives the turns and branches that are live, ``pair`` the turn a
    change made now belongs to.
    """

    path: Callable[[Any], Collection[Pair]]
    pair: Callable[[Any], Pair | None]
    changed: Callable[[Any, NoteChange], None]
    seen: Callable[[Any, list[str], Pair | None], None]


class Notes:
    """Changes of notes in order, with the state they leave on a branch.

    Without an agent, and for several that share a session, there is no one
    conversation to follow: then every change counts.
    """

    def __init__(self) -> None:
        self._changes: list[NoteChange] = []
        self._seen: dict[str, set[Pair | None]] = {}
        self._agents: list[ref[Any]] = []
        self._host: NotesHost | None = None
        self._outside: Pair | None = None
        self._files: dict[tuple[str, Pair], FileChanged] = {}

    def bind(self, agent: Any, host: NotesHost) -> None:
        """Connect the notes to an agent whose creature writes them."""
        self._host = host
        if all(known is not agent for known in self._bound()):
            self._agents.append(ref(agent))

    def _bound(self) -> list[Any]:
        agents = [known() for known in self._agents]
        return [agent for agent in agents if agent is not None]

    def _path(self) -> Collection[Pair] | None:
        agents = self._bound()
        return self._host.path(agents[0]) if len(agents) == 1 else None

    def now(self) -> Pair | None:
        """The turn a change made now belongs to."""
        agents = self._bound()
        return self._host.pair(agents[0]) if len(agents) == 1 else None

    def load(
        self,
        changes: Iterable[NoteChange],
        seen: Iterable[tuple[str, Pair | None]] = (),
    ) -> None:
        """Take in recorded changes that are not here yet, without recording them.

        Those of kept notes are left out: their files say what holds.
        """
        known = {change.id for change in self._changes}
        self._changes.extend(
            c for c in changes if c.id not in known and c.where == SESSION
        )
        for change_id, pair in seen:
            self._seen.setdefault(change_id, set()).add(pair)

    # -- reading ---------------------------------------------------------

    def current(self) -> dict[str, NoteChange]:
        """The notes as they stand on the live branch, the oldest change first."""
        return self.at(None)

    def at(self, pairs: Collection[Pair] | None) -> dict[str, NoteChange]:
        """The notes left by the changes of ``pairs`` and those of no turn."""
        if pairs is None:
            pairs = self._path()
        state: dict[str, NoteChange] = {}
        for change in self._changes:
            if change.pair is None or pairs is None or change.pair in pairs:
                state.pop(change.name, None)
                state[change.name] = change
        return {
            name: change for name, change in state.items() if change.text is not None
        }

    def history(self) -> dict[str, list[NoteChange]]:
        """Every change that counts on the live branch by note, the oldest first."""
        pairs = self._path()
        found: dict[str, list[NoteChange]] = {}
        for change in self._changes:
            if change.pair is None or pairs is None or change.pair in pairs:
                found.setdefault(change.name, []).append(change)
        return found

    def get(self, name: str) -> NoteChange | None:
        """The note ``name`` on the live branch."""
        return self.current().get(name)

    def age(
        self, note: NoteChange, pairs: Collection[Pair] | None = None
    ) -> tuple[int | None, int] | None:
        """Turns of ``pairs`` since ``note`` was written as a whole, and last changed.

        None for a change of no turn; the first is None when only the edits have one.
        """
        if pairs is None:
            pairs = self._path()
        if note.pair is None or pairs is None:
            return None
        whole = note
        for change in self._changes:
            if change.name == note.name and not change.edited:
                if change.pair is None or change.pair in pairs:
                    whole = change
            if change is note:
                break
        turns = {turn for turn, _ in pairs}
        whole_age = whole.pair and sum(turn > whole.pair[0] for turn in turns)
        return whole_age, sum(turn > note.pair[0] for turn in turns)

    def changes_by(self, author: str) -> list[NoteChange]:
        """Every change ``author`` made, on any branch."""
        return [change for change in self._changes if change.by == author]

    @property
    def recorded(self) -> bool:
        """Whether anything here comes from, or goes to, the session's event log."""
        return bool(self._seen) or any(c.by != EARLIER for c in self._changes)

    def __contains__(self, name: str) -> bool:
        return name in self.current()

    def __len__(self) -> int:
        return len(self.current())

    # -- what the creature has seen --------------------------------------

    def mark_seen(self, changes: Iterable[NoteChange], pair: Pair | None) -> None:
        """Note that the creature has read ``changes``, in turn ``pair``."""
        self.mark_ids([c.id for c in changes if not self.has_seen(c)], pair)

    def mark_ids(self, ids: Iterable[str], pair: Pair | None) -> None:
        """Note that the creature has read the changes with these ids."""
        new = [change_id for change_id in ids if not self.has_read(change_id)]
        for change_id in new:
            self._seen.setdefault(change_id, set()).add(pair)
        if new:
            for agent in self._bound():
                self._host.seen(agent, new, pair)

    def has_seen(self, change: NoteChange) -> bool:
        """Whether the creature wrote ``change`` or read it on the live branch."""
        if change.where == SESSION and change.by in (CREATURE, EARLIER):
            return True
        return self.has_read(change.id)

    def seen_ids(self) -> list[str]:
        """Ids of what the creature has read on the live branch."""
        pairs = self._path()
        return [i for i, seen in self._seen.items() if _counts(seen, pairs)]

    def was_read(self, change_id: str) -> bool:
        """Whether the creature has read a change on any branch."""
        return change_id in self._seen

    def has_read(self, change_id: str) -> bool:
        """Whether the creature has read the change with this id on the live branch."""
        seen = self._seen.get(change_id)
        return bool(seen) and _counts(seen, self._path())

    def mark_told(self, changes: Iterable[NoteChange], pair: Pair | None) -> None:
        """Note that the creature knows of ``changes`` without having read them."""
        self.mark_ids(told_ids(changes), pair)

    def was_told(self, change: NoteChange) -> bool:
        """Whether :meth:`mark_told` holds for ``change`` on the live branch."""
        return self.has_read(*told_ids([change]))

    def unseen(self) -> list[NoteChange]:
        """The newest change of every note the creature does not know yet.

        A deletion counts only when the creature knew the deleted note.
        """
        pairs = self._path()
        last: dict[str, NoteChange] = {}
        known: set[str] = set()
        for change in self._changes:
            if change.pair is not None and pairs is not None:
                if change.pair not in pairs:
                    continue
            if self.has_seen(change):
                known.add(change.name)
            last.pop(change.name, None)
            last[change.name] = change
        return [
            change
            for change in last.values()
            if not self.has_seen(change)
            and (change.text is not None or change.name in known)
        ]

    # -- changing --------------------------------------------------------

    def write(
        self, name: str, text: str, by: str, *, base: str | None = None
    ) -> NoteChange:
        """Set the text of a note.

        The creature may not write over a change it has not seen, and a client
        that names the change it edited (``base``) not over a newer one: both
        raise :class:`NoteConflict`. A certain key is masked, except in what the
        user typed.
        """
        return self._write(name, text, by, base=base)

    def _write(
        self, name: str, text: str, by: str, *, base: str | None, edited: bool = False
    ) -> NoteChange:
        name = check_name(name)
        self._check_seen(name, by, base)
        if by == USER:
            secret = find_secret(text)
        else:
            text, secret = mask_secrets(text)
        return self._add(name, text, by, secret=secret, edited=edited)

    def edit(self, name: str, old: str, new: str, by: str) -> NoteChange:
        """Replace the one occurrence of ``old``; raises ``ValueError`` otherwise."""
        name = check_name(name)
        note = self.get(name)
        if note is None:
            raise ValueError(f"There is no note '{name}'")
        self._check_seen(name, by, None)
        text = replace_once(note, old, new)
        return self._write(name, text, by, base=None, edited=True)

    def delete(self, name: str, by: str, *, base: str | None = None) -> bool:
        """Delete a note; return whether there was one."""
        if self.get(name) is None:
            return False
        self._check_seen(name, by, base)
        self._add(name, None, by)
        return True

    def clear(self, by: str) -> int:
        """Delete every note and return how many there were."""
        names = list(self.current())
        for name in names:
            self._add(name, None, by)
        return len(names)

    def tool_used(self, name: str) -> None:
        """Note that this turn reads text from outside, which its notes may repeat."""
        if name in OUTSIDE_TOOLS or name.startswith(OUTSIDE_PREFIX):
            self._outside = self.now()

    def reads_outside(self) -> bool:
        """Whether the turn that runs now has read text from outside."""
        now = self.now()
        return now is not None and self._outside == now

    # -- the work beside the notes ---------------------------------------

    def turns(self) -> list[int] | None:
        """The turns of the live branch, or None without one conversation to follow."""
        pairs = self._path()
        return None if pairs is None else sorted({turn for turn, _ in pairs})

    def file_changed(self, path: str) -> None:
        """Note that this turn changed the file at ``path``."""
        if (now := self.now()) is not None:
            self._know_file(FileChanged(path, *now, time.time()))

    def _know_file(self, change: FileChanged) -> None:
        key = (change.path, (change.turn, change.branch))
        self._files.pop(key, None)
        self._files[key] = change
        if len(self._files) > _FILES_KNOWN:
            self._files.pop(next(iter(self._files)))

    def changed_files(self) -> list[FileChanged]:
        """The files changed on the live branch, the last one last."""
        pairs = self._path()
        return [
            change
            for (_, pair), change in self._files.items()
            if pairs is None or pair in pairs
        ]

    def saved_files(self) -> list[list[Any]]:
        """The changes of files as a session stores them."""
        return [[f.path, f.turn, f.branch, f.at] for f in self._files.values()]

    def load_files(self, saved: Iterable[Iterable[Any]]) -> None:
        """Take in what :meth:`saved_files` gave."""
        for row in saved:
            self._know_file(FileChanged(*row))

    # --------------------------------------------------------------------

    def _check_seen(self, name: str, by: str, base: str | None) -> None:
        current = self.get(name)
        if current is None:
            return
        stale = base is not None and base != current.id
        if stale or (by == CREATURE and not self.has_seen(current)):
            earlier = (c for c in self._changes if c.name == name and c is not current)
            was_read = any(self.has_seen(change) for change in earlier)
            if by == CREATURE:
                self.mark_seen([current], self.now())
            raise NoteConflict(current, was_read)

    def _add(
        self,
        name: str,
        text: str | None,
        by: str,
        secret: str = "",
        edited: bool = False,
    ) -> NoteChange:
        now = self.now()
        change = NoteChange(
            name=name,
            text=text,
            by=by,
            pair=None if by in (USER, CODE) else now,
            secret=secret,
            edited=edited,
            after_web=by not in (USER, CODE)
            and text is not None
            and self.reads_outside(),
        )
        self._changes.append(change)
        logger.debug("Note changed", note=name, by=by)
        for agent in self._bound():
            try:
                self._host.changed(agent, change)
            except Exception as e:  # recording must not lose the note itself
                logger.warning("Note change not recorded", note=name, error=str(e))
        return change


def told_ids(changes: Iterable[NoteChange]) -> list[str]:
    """The marks of changes the creature knows of but has not read."""
    return [_TOLD + change.id for change in changes]


def _counts(seen: set[Pair | None], pairs: Collection[Pair] | None) -> bool:
    """Whether something seen in the turns ``seen`` is known in those of ``pairs``."""
    return pairs is None or None in seen or not seen.isdisjoint(pairs)


def notes_of(agent: Any) -> Notes | None:
    """The notes of a running agent, or None when it has no session state."""
    pad = getattr(getattr(agent, "session", None), "scratchpad", None)
    return getattr(pad, "notes", None)
