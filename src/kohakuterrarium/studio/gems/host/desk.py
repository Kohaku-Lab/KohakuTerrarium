"""What the plugin of a Gem works with: its words, its list, and the whole KT."""

import asyncio
from dataclasses import dataclass, field, replace
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any, Callable

from kohakuterrarium.builtins.plugins.gems.specs import BOOK_TOOL
from kohakuterrarium.core.incoming.readers import who_reads
from kohakuterrarium.core.incoming.startup_output import output_turn
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.looks.made import MadeLooks, looks_folder
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.stickers import shelf, without_marks
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.modules.plugin.creature import ELSEWHERE, MemoryNote
from kohakuterrarium.studio.chat.record import MINE
from kohakuterrarium.studio.gems.book.hand import BookHand
from kohakuterrarium.studio.gems.book.store import UserBook
from kohakuterrarium.studio.gems.host.screens import has_browser, has_computer
from kohakuterrarium.studio.gems.places.asked import answered
from kohakuterrarium.studio.gems.places.rooms import OwnRooms
from kohakuterrarium.studio.gems.record.folder import GemFolder
from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.studio.gems.rhythm.plan import GIVEN, slot_times
from kohakuterrarium.studio.gems.rhythm.times import (
    parse_wake,
    said_hours,
    say_rule,
    say_time,
    zone_of,
)
from kohakuterrarium.studio.gems.talk.prompt import prompt
from kohakuterrarium.studio.gems.talk.reasons import ASKED
from kohakuterrarium.studio.identity.ui_prefs import language_of
from kohakuterrarium.studio.manage import letters
from kohakuterrarium.studio.manage.afar.rows import model_of
from kohakuterrarium.studio.manage.caller import Caller, Outcome, Post
from kohakuterrarium.studio.manage.clock import clock_of
from kohakuterrarium.studio.manage.in_hand import in_hand
from kohakuterrarium.studio.manage.manage import Manage
from kohakuterrarium.studio.manage.point.seen import looked_at
from kohakuterrarium.studio.manage.record.entries import (
    given_values,
    noted,
    work_lines,
)
from kohakuterrarium.studio.manage.record.work import WorkItem
from kohakuterrarium.studio.manage.views import SessionView
from kohakuterrarium.studio.manage.watch.watcher import Watcher
from kohakuterrarium.utils.platform.own_folders import own_folders
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

DID_KEPT = 200
UNKNOWN_PROJECTS = "- not known: KT could not look; kt_look(at='projects') lists them"
UNKNOWN_SESSIONS = "Not known, nor what is new in the sessions: KT could not look."


@dataclass
class Around:
    """What a Gems is told of KT as it wakes, in words.

    ``runs`` and ``sessions``: what runs, and the sessions with something new;
    ``projects`` has the lines about the projects. ``whole`` is false when KT could not
    look; ``silent`` has the machines that did not answer, and since when.
    """

    runs: str = ""
    sessions: str = ""
    projects: list[str] = field(default_factory=list)
    silent: dict[str, float] = field(default_factory=dict)
    whole: bool = True


class Desk:
    """The book of a Gem, and the way of its tools to :class:`Manage`."""

    def __init__(
        self,
        service: Any,
        folder: GemFolder,
        gem: Gem,
        manage: Manage,
        watcher: Watcher,
        now: Callable[[], float],
        home: Callable[[], str],
        changed: Callable[[], None],
        saw: Callable[[SessionView, list[str]], None],
        book: UserBook,
    ) -> None:
        self._service = service
        self._folder = folder
        self._gem = gem
        self._manage = manage
        self._watcher = watcher
        self._now = now
        self._home = home
        self._changed = changed
        self._saw = saw
        self.agent: Any = None
        self._made = MadeLooks(
            [looks_folder(path) for path in manage.reach.session_dirs]
        )
        # What its look can do, and which look that is.
        self._acts: tuple[str, dict[str, str]] = ("", {})
        # Its chat apps; set by the Gem.
        self.places: Any = None
        # What it runs on; set by its session.
        self.model: Any = None
        # The channels and creatures of its own session.
        self.rooms = OwnRooms(service, gem.state, self._is_chat, changed)
        # When the user wrote to it last, since KT runs.
        self.talked_at = 0.0
        # What it did that is not in the diary yet.
        self.did: list[dict[str, Any]] = []
        self.book = BookHand(book, gem, now, self._others_ids)
        # The folders in which its user keeps their things.
        self._keeps: list[str] = []
        # The turns it did that in.
        self.turns: set[int] = set()
        # When the first of them began that has no number; no user began that one.
        self.loose_since: float | None = None
        # The files of the sessions whose letters it reads in the turn it is in.
        self.wrote: set[str] = set()

    # For the plugin

    def belongs_to(self, agent: Any) -> bool:
        return agent is not None and agent is self.agent

    def prompt(self) -> str:
        return prompt(
            self._gem,
            self._changes(),
            keeps=self._keeps,
            browser=has_browser(self.agent),
            computer=has_computer(self.agent),
            stickers=self._gem.settings.stickers and bool(shelf()),
            others=self._others(),
            acts=self.acts(),
        )

    def _others(self) -> list[str]:
        """The other Gems of this KT, by name."""
        house = letters.house(as_engine(self._service), "gems")
        names = [one.name for one in house.living()] if house is not None else []
        return sorted(name for name in names if name != self._gem.name)

    def _others_ids(self) -> list[str]:
        house = letters.house(as_engine(self._service), "gems")
        living = house.living() if house is not None else []
        return [one.id for one in living if one.id != self._gem.id]

    def acts(self) -> dict[str, str]:
        """What its figure can do: each act by the words it is told with."""
        look = self._gem.look
        if self._acts[0] != look:
            self._acts = (look, self._made.acts(look))
        return self._acts[1]

    async def turn_ends(self) -> None:
        """The next turn runs on the model that was chosen during this one."""
        await self.model.follow(turn_ends=True)

    def user_writes(self) -> None:
        """Whoever writes to it has seen the results that have rung."""
        self.talked_at = self._now()
        self._folder.results.seen(self.talked_at)

    async def looked_at(self) -> str:
        """The session the user had open last, in one line."""
        return await looked_at(self._service, self._home())

    def ways(self) -> str:
        return self.places.page()

    async def look_at_folders(self) -> None:
        """Know where the user keeps their things: an account in its own folder."""
        own = self._manage.reach.folder
        self._keeps = [own] if own else await asyncio.to_thread(own_folders)

    async def others_in_hand(self) -> list[str]:
        """What each other Gems and Symbiont of this KT is at, one line each."""
        try:
            return await in_hand(self._service, self._gem.name)
        except Exception as exc:  # noqa: BLE001 - it can still ask them
            logger.warning("What the others have in hand is not known", error=str(exc))
            return []

    def _changes(self) -> str:
        """Where it works on ideas of its own: its folder, or a part of the account's."""
        own, reach = str(self._folder.changes), self._manage.reach
        if reach.folder and reach.protects(own):
            return str(Path(reach.folder) / ".gems" / self._gem.id)
        return own

    def open_places(self) -> list[str]:
        """The chat places where others read what it writes."""
        places = self.places.door.record.places
        return [one.address for one in places if one.kind != MINE]

    def _is_chat(self, address: str) -> bool:
        return self.places.door.find(address) is not None

    async def call(
        self, name: str, args: dict[str, Any], context: ToolContext | None = None
    ) -> Outcome:
        """Carry out one tool call of the Gem; ``context`` is that of its creature."""
        if name == BOOK_TOOL:
            return await self.book.call(args)
        gem, model = self._gem, model_of(self.agent)
        caller = Caller("gem", gem.id, gem.name, home=self._home(), model=model)
        here = await self.rooms.send(args, context) if name == "kt_send" else None
        with clock_of(zone_of(self._gem.settings.timezone)):
            outcome = here or await self._manage.call(
                caller, name, args, book=self, worker=self._gem.settings.worker
            )
        if name == "kt_look" and self.agent and (readers := who_reads(self.agent)):
            outcome = replace(outcome, text=f"{outcome.text}\n\n{readers}")
        if outcome.room:
            state, room = self._gem.state, outcome.room
            answered(state, room["room"], room["held_for"])
        if outcome.did:
            did = dict(outcome.did)
            if manager := did.pop("letter_to", ""):
                letters_to = self._gem.state.letters_to
                letters_to.setdefault(manager.casefold(), []).append(self._now())
            if place := did.pop("at", ""):
                did["place"] = place
            self._note_did(did)
        self._changed()
        return outcome

    def _note_did(self, did: dict[str, Any]) -> None:
        self.did = [*self.did, {**did, "at": self._now()}][-DID_KEPT:]
        self._did_in(output_turn(self.agent)[0] or 0)

    def _did_in(self, turn: int) -> None:
        """Remember the turn of a deed, so that its cost can be told with it."""
        self.turns.add(turn)
        if not turn and self.loose_since is None:
            creatures = as_engine(self._service).list_creatures()
            own = next((one for one in creatures if one.agent is self.agent), None)
            began = ((own and own.turn_status()) or {}).get("started_at")
            if began:
                self.loose_since = datetime.fromisoformat(began).timestamp()

    async def look_around(self, since: float) -> Around:
        """What goes on in KT and what is new in it after ``since``.

        Of a machine that could not be asked at the looks before, all that is new since.
        """
        caller = Caller("gem", self._gem.id, self._gem.name, home=self._home())
        first, silent = self._gem.looks_after, self._gem.state.silent
        found = Around()
        with clock_of(zone_of(self._gem.settings.timezone)):
            try:
                changed = await self._manage.changed(first, since, silent)
                found.projects = changed.lines()
                found.silent = {at: silent.get(at, since) for at in changed.silent}
            except Exception as exc:  # noqa: BLE001 - it can still look by itself
                logger.warning("The projects were not looked at", error=str(exc))
                found.projects, found.whole = [UNKNOWN_PROJECTS], False
            back = {at: when for at, when in silent.items() if at not in found.silent}
            try:
                told = await self._manage.glance(caller, since, back)
                found.runs, found.sessions = told
            except Exception as exc:  # noqa: BLE001 - it can still look by itself
                logger.warning("What goes on in KT is not known", error=str(exc))
                found.runs, found.sessions, found.whole = UNKNOWN_SESSIONS, "", False
        return found

    async def language(self) -> str:
        """The language in which KT speaks to the user."""
        return await asyncio.to_thread(language_of, self._manage.reach.user_id)

    def take_did(self) -> list[dict[str, Any]]:
        """What it did since the last entry of the diary; it counts as written down."""
        did, self.did, self.turns, self.loose_since = self.did, [], set(), None
        return did

    # The book

    def ask(self, version: str, title: str, text: str, renews: str) -> None:
        """Ring with a question that stands in its own session; the chat apps get it too.

        ``renews`` is the unanswered version it takes the place of, without a ring.
        """
        if not (renews and self._folder.results.renew(renews, version, text)):
            result = self._ring(text, [], question=version)
            self._note_did({"do": "asked", "result": result["id"], "text": title})
        self._changed()

    def is_over(self, result: dict[str, Any]) -> bool:
        """Whether ``result`` tells of a question that waits for the user no more."""
        if not result.get("question") or self.agent is None:
            return False
        listed = self.agent.output_router.widgets.questions.listed
        return all(row["id"] != result["question"] for row in listed)

    def note_answers(self) -> None:
        """Count what rings, or will, for a question that is over as known."""
        results = self._folder.results
        for result in list(results):
            if not result["opened"] and self.is_over(result):
                results.opened(result["id"], now=self._now())

    def _ring(self, text: str, files: list[str], question: str = "") -> dict[str, Any]:
        reasons = (self._gem.state.open_wake or {}).get("reasons", [])
        result = self._folder.results.add(
            text,
            now=self._now(),
            settings=self._gem.settings,
            files=files,
            awaited=GIVEN in reasons or ASKED in reasons,
            question=question,
        )
        self.places.told(result)
        return result

    def tell(self, text: str, files: list[str]) -> Outcome:
        text = without_marks(text)
        if not (text or files):
            return Outcome("A result is told in words, without a sticker.", failed=True)
        result = self._ring(text, files)
        when = ""
        if result["ring_at"] > self._now():
            zone = zone_of(self._gem.settings.timezone)
            when = f"; it rings at {say_time(result['ring_at'], zone)}"
        return Outcome(
            f"The user has it{when}.",
            did={
                "do": "told",
                "result": result["id"],
                "text": text,
                **({"files": files} if files else {}),
            },
        )

    async def post(self, address: str, post: Post) -> Outcome | None:
        return await self.places.post(address, post)

    def follow(self, session: SessionView, *, always: bool) -> bool:
        """Hear from a session; one it only answers writes again when it wants more."""
        if session.path in self.wrote and not always:
            return False
        self._watcher.follow(session.path, always=always, view=session)
        return True

    def unfollow(self, session: SessionView, *, ends: bool = False) -> None:
        self._watcher.unfollow(session.path, ends=ends)

    def saw(self, session: SessionView, creatures: list[str]) -> None:
        self._saw(session, creatures)

    def work(self, args: dict[str, Any], session: SessionView | None) -> Outcome:
        """Show the list, change an entry of it, choose the next wake-up or an act."""
        given = {key: args[key] for key in args if args[key] not in (None, "")}
        if "figure" in given:
            self._gem.state.figure = self._act(str(given.pop("figure")))
            if not given:
                return Outcome("Your figure shows it when this turn is over.")
        item_id, what = given.get("item"), given.get("what")
        if not given:
            return Outcome(self.show())
        if not item_id and not what:
            return self._choose_wake(given)
        values = self._values(given, session)
        list_, now = self._folder.work, self._now()
        before = None
        if item_id:
            name = str(item_id).strip()
            before = next((one.state for one in list_ if one.id == name), None)
            item = list_.change(name, now=now, by="gem", **values)
        else:
            item = list_.add(values.pop("what"), now=now, by="gem", **values)
        self._listen(item, session)
        text = f"{item.id} is {item.state}."
        if item.wake and item.is_open:
            zone = zone_of(self._gem.settings.timezone)
            text += f" It wakes you {say_rule(item.wake, zone)}."
        # A new note or time of an entry is no deed.
        return Outcome(text, did=noted(item) if item.state != before else None)

    def show(self) -> str:
        """The open entries as the Gem reads them."""
        zone = zone_of(self._gem.settings.timezone)
        lines = work_lines(self._folder.work, {}, partial(say_rule, zone=zone))
        return "\n".join(lines) or "Your list is empty."

    def kept(self) -> list[MemoryNote]:
        """The list and the book, for plugins that read what the Gem has noted."""
        at = max((item.changed for item in self._folder.work), default=0.0)
        return [
            MemoryNote("its list", self.show(), ELSEWHERE, at, True),
            self.book.kept(),
        ]

    def _act(self, said: str) -> str:
        """The act that is meant by ``said``, its name with or without the meaning."""
        name, acts = said.strip().casefold(), self.acts()
        if name == "none":
            return ""
        for words, act in acts.items():
            if name in (act, words.casefold()):
                return act
        raise InvalidRequestError(f"'figure' is one of {', '.join(acts)}, or none")

    def _choose_wake(self, given: dict[str, Any]) -> Outcome:
        if "wake" not in given:
            raise InvalidRequestError(
                "Name an 'item', or say 'what' it is; or give 'wake' alone to choose "
                "your next time"
            )
        state = self._gem.state
        rule = self._rule(given["wake"])
        if rule is None:
            state.chosen_at, state.chosen_for = None, ""
            return Outcome("No time of your own is set. You wake at the usual ones.")
        if rule["kind"] != "once":
            raise InvalidRequestError(
                "Your own next time is one time. Every day you wake at "
                f"{said_hours(slot_times(self._gem.settings))} already. Something else "
                "that comes again gets an entry: what='...', wake='weekly mon 10:00'"
            )
        state.chosen_at = rule["at"]
        state.chosen_for = str(given.get("note") or "")
        at = say_time(rule["at"], zone_of(self._gem.settings.timezone))
        return Outcome(f"You wake at {at}, or earlier when something happens.")

    def _values(
        self, given: dict[str, Any], session: SessionView | None
    ) -> dict[str, Any]:
        values = given_values(given, session)
        if "wake" in given:
            values["wake"] = self._rule(given["wake"])
            values["woken_until"] = self._now()
        return values

    def _rule(self, text: Any) -> dict[str, Any] | None:
        if str(text).strip().lower() == "none":
            return None
        zone = zone_of(self._gem.settings.timezone)
        return parse_wake(str(text), self._now(), zone)

    def _listen(self, item: WorkItem, session: SessionView | None) -> None:
        """Hear from the session of an open entry; ``session`` when it was just named."""
        if item.session_path and item.is_open:
            self._watcher.follow(item.session_path, always=True, view=session)


__all__ = ["Around", "Desk"]
