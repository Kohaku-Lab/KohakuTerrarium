"""The history of a creature in a KT server, as an attached ktui holds it: the last turns,
and further back what was asked for."""

import asyncio
import time
from collections.abc import Awaitable, Callable

from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.session.conversation.continuation import normalize_branch_view
from kohakuterrarium.terminal.ktui.history.turns import (
    RESUME_TURNS,
    USER_KINDS,
    turns_in,
)

# most pages one reading asks for
PAGES = 25

Ask = Callable[[str | None], Awaitable[dict]]


class RemoteHistory:
    """``agent.session_store`` of a remote creature: the newest part of its events."""

    def __init__(self) -> None:
        self.events: list[dict] = []
        # the version chosen per turn, as the server said last
        self.branches: dict[int, int] = {}
        # where the server goes on before the first event held; None when it is the first
        self._before: str | None = None
        # what the creature asks the user, and when that was read last
        self.questions: list[OutputEvent] = []
        self.questions_at = 0.0
        # those that are answered already, while the server holds the answer for a machine
        self.answered: set[str] = set()
        # the calls that run on beside the turns, by the same reading
        self.background: set[str] = set()
        # whether the last reading for a drawing had an answer
        self.current = False
        # what the last reading leaves out: the reply being written (``text``), and up to
        # which frame both have everything (``position``)
        self.live: dict = {}
        # whether a turn runs, where the creature does not answer and its file says it
        self.in_turn: bool | None = None
        self._id: str | None = None
        self._lock = asyncio.Lock()

    @property
    def unread(self) -> bool:
        """Whether the history has more before the events held."""
        return self._before is not None

    @property
    def last_turn(self) -> int:
        """The number of the newest turn held; 0 when none is."""
        return max((e.get("turn_index") or 0 for e in self.events), default=0)

    def get_events(self, name: str) -> list[dict]:
        return list(self.events)

    async def read(self, ask: Ask, anew: bool = False) -> None:
        """What came since the last reading, or the last turns the first time. ``anew``
        also reads again what is held. ``ask(before)`` gives a page of the history."""
        async with self._lock:
            events: list[dict] = []
            before: str | None = None
            held = {e.get("event_id"): i for i, e in enumerate(self.events)}
            start = self.events[0].get("event_id") if self.events else None
            for count in range(PAGES):
                asked = time.monotonic()
                body = await ask(before)
                page = body.get("history_page") or {}
                if not count:
                    self.questions, self.questions_at = _asked(body), asked
                    self.background = _beside(body)
                    self.live = body.get("live") or {}
                    from_file = body.get("from_file")
                    self.in_turn = body["is_processing"] if from_file else None
                    branches = normalize_branch_view(body.get("branch_view")) or {}
                    history_id = page.get("history_id")
                    if history_id != self._id:
                        held = {}
                elif page.get("reset_required"):
                    break
                events = list(body.get("events") or []) + events
                before = page.get("before") if page.get("has_older") else None
                if before is None or not events:
                    break
                ids = [event.get("event_id") for event in events]
                if held:
                    if start in ids or (ids[0] in held and not anew):
                        break
                elif self._holds(events, branches, RESUME_TURNS):
                    break
            place = held.get(events[0].get("event_id")) if events else None
            if place:
                events, before = self.events[:place] + events, self._before
            self.events, self.branches = events, branches
            self._before, self._id = before, history_id

    async def read_back(self, ask: Ask, turns: int) -> None:
        """Reads further back until ``turns`` turns are held, or all of them."""
        async with self._lock:
            for _ in range(PAGES):
                if not self.unread or self._holds(self.events, self.branches, turns):
                    return
                body = await ask(self._before)
                page = body.get("history_page") or {}
                if page.get("reset_required"):
                    # another history by now: the next reading begins at its end
                    self._id = None
                    return
                self.events = list(body.get("events") or []) + self.events
                self._before = page.get("before") if page.get("has_older") else None

    @staticmethod
    def _holds(events: list[dict], branches: dict[int, int], turns: int) -> bool:
        said = sum(event.get("type") in USER_KINDS for event in events)
        return said >= turns and turns_in(events, branches) >= turns


def _beside(body: dict) -> set[str]:
    """The jobs in the background; between two turns every running one is."""
    going = body.get("background_job_ids") or ()
    if not body.get("is_processing"):
        going = [*going, *(body.get("live_job_ids") or ())]
    return set(going)


def _asked(body: dict) -> list[OutputEvent]:
    return [
        OutputEvent(
            type=one["type"], id=one["id"], interactive=True, payload=one["payload"]
        )
        for one in body.get("questions") or ()
    ]
