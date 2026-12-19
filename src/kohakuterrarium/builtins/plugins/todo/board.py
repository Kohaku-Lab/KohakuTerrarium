"""The saved to-do lists of one creature, one per turn and branch that set one."""

from typing import Any

from kohakuterrarium.builtins.tools.todo import Item, parse_items
from kohakuterrarium.core.conversation.continuation import live_branch_path
from kohakuterrarium.modules.plugin.base import PluginContext

STATE_KEY = "lists"
MAX_REVISIONS = 50

# ``{"turn": int, "branch": int, "items": [...]}``; turn 0 precedes any user turn.
Revision = dict[str, Any]


class ListHistory:
    """Reads and writes the list that belongs to the live conversation branch.

    The session store is read every time, since the engine can attach or swap
    it while the creature runs; without a store the lists live in memory.
    """

    def __init__(self) -> None:
        self._context: PluginContext | None = None
        self._memory: list[Revision] = []
        self._store: Any = None

    def bind(self, context: PluginContext) -> None:
        """Use ``context``'s creature and drop lists a forked session cannot reach."""
        self._context = context
        self._store = None
        self._sync_store()

    def current(self) -> list[Item]:
        """The newest list set on the live branch, or an empty one."""
        return self.current_with_source()[0]

    def current_with_source(self) -> tuple[list[Item], tuple[int, int]]:
        """The live list and the ``(turn, branch)`` revision it came from."""
        path = self._path()
        for revision in reversed(self._revisions()):
            if _on_path(revision, path):
                return list(revision["items"]), (revision["turn"], revision["branch"])
        return [], (0, 0)

    def live_path(self) -> dict[int, int]:
        """The live branch path: turn index -> branch id."""
        return self._path()

    def replace(self, items: list[Item]) -> None:
        """Save ``items`` as the list of the current turn and branch."""
        path = self._path()
        turn = max(path, default=0)
        branch = path.get(turn, 0)
        kept = [
            r for r in self._revisions() if (r["turn"], r["branch"]) != (turn, branch)
        ]
        kept.append({"turn": turn, "branch": branch, "items": items})
        self._write(self._prune(kept))

    def _prune(self, revisions: list[Revision]) -> list[Revision]:
        """Trim oldest off-path revisions; every revision on the live path stays."""
        if len(revisions) <= MAX_REVISIONS:
            return revisions
        path = self._path()
        protected = [r for r in revisions if _on_path(r, path)]
        room = max(0, MAX_REVISIONS - len(protected))
        unprotected = [r for r in revisions if not _on_path(r, path)]
        keep_unprotected = {id(r) for r in unprotected[-room:]} if room else set()
        return [r for r in revisions if _on_path(r, path) or id(r) in keep_unprotected]

    def _sync_store(self) -> None:
        """Adopt the current session store, resetting lists when it changes."""
        context = self._context
        store = context.session_store if context is not None else None
        if store is self._store:
            return
        previous = self._store
        self._store = store
        if store is None:
            if previous is not None:
                self._memory = []
            return
        saved = context.get_state(STATE_KEY)
        rows = _rows(saved)
        if isinstance(saved, dict):
            if saved.get("session") != self._session_id():
                kept = [r for r in rows if _on_path(r, self._path())]
                self._memory = kept
                self._write(kept)
            else:
                self._memory = rows
        elif previous is not None:
            self._memory = []

    def _path(self) -> dict[int, int]:
        agent = self._context.host_agent if self._context is not None else None
        return live_branch_path(agent)

    def _session_id(self) -> str | None:
        store = self._context.session_store if self._context is not None else None
        return store.session_id if store is not None else None

    def _revisions(self) -> list[Revision]:
        self._sync_store()
        if self._store is None:
            return self._memory
        saved = self._context.get_state(STATE_KEY)
        if saved is None:
            return self._memory
        if not isinstance(saved, dict):
            return []
        return _rows(saved)

    def _write(self, revisions: list[Revision]) -> None:
        self._memory = revisions
        if self._context is not None and self._context.session_store is not None:
            self._context.set_state(
                STATE_KEY, {"session": self._session_id(), "lists": revisions}
            )


def on_live_path(turn: int, branch: int, path: dict[int, int]) -> bool:
    """Whether revision ``(turn, branch)`` lies on the live branch ``path``."""
    return turn == 0 or path.get(turn) == branch


def _on_path(revision: Revision, path: dict[int, int]) -> bool:
    return on_live_path(revision["turn"], revision["branch"], path)


def _rows(saved: Any) -> list[Revision]:
    rows = saved.get("lists") if isinstance(saved, dict) else None
    return [r for row in rows or [] if (r := _checked(row)) is not None]


def _checked(row: Any) -> Revision | None:
    """``row`` as a revision, or ``None`` when a saved row is unreadable."""
    try:
        return {
            "turn": int(row["turn"]),
            "branch": int(row["branch"]),
            "items": parse_items(row["items"]),
        }
    except (KeyError, TypeError, ValueError):
        return None
