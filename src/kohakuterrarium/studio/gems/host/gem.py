"""One living Gem: it waits for its next time, wakes up, and waits again."""

import asyncio
import time
from dataclasses import asdict, replace
from datetime import datetime
from typing import Any, Callable

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.builtins.plugins.gems.specs import BOOK_TOOL
from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.session.unread_mail import until_kept
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.gems.book.store import UserBook
from kohakuterrarium.studio.gems.host.desk import Around, Desk
from kohakuterrarium.studio.gems.host.session import GemSession, is_lost
from kohakuterrarium.studio.gems.host.traces import left_behind
from kohakuterrarium.studio.gems.host.turn import TurnReport, cost_of, run_turn
from kohakuterrarium.studio.gems.places import asked
from kohakuterrarium.studio.gems.places.pictures import symbol_parts
from kohakuterrarium.studio.gems.places.places import GemPlaces
from kohakuterrarium.studio.gems.record.folder import GemFolder
from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.studio.gems.rhythm.plan import (
    FIRST,
    GIVEN,
    RETRY,
    WEEK,
    Cause,
    causes,
    due,
    next_morning,
    next_wake,
    waits_for,
)
from kohakuterrarium.studio.gems.rhythm.times import zone_of
from kohakuterrarium.studio.gems.talk.reasons import (
    ASKED,
    CUT,
    OF_ITS_DAY,
    OUTSIDE,
    ROOM,
    TALKED,
    TOO_LONG,
    UNANSWERED,
    WROTE,
    heard,
    is_letter,
    is_result,
    trouble,
)
from kohakuterrarium.studio.gems.talk.wake_text import shorter, wake_text
from kohakuterrarium.studio.gems.talk.ways import ANSWERS
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.change.change import interrupt
from kohakuterrarium.studio.manage.clock import clock_of
from kohakuterrarium.studio.manage.look import member_line
from kohakuterrarium.studio.manage.manage import Manage
from kohakuterrarium.studio.manage.record.calls import SILENT, STOPPED, Calls
from kohakuterrarium.studio.manage.record.work import WorkItem
from kohakuterrarium.studio.manage.views import Member, SessionView, sessions
from kohakuterrarium.studio.manage.watch.watcher import SHORTEST_PAUSE_S, Watcher
from kohakuterrarium.terrarium.service.direct import send_direct
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.clock import SET_BACK_S, Clock
from kohakuterrarium.utils.timing.happenings import Happening

logger = get_logger(__name__)

HOUR_S = 3600
DAY_S = 86400
AGAIN_AFTER_ERROR_S = 60
# For so long a provider may still have its conversation in the cache.
CACHE_KEPT_S = HOUR_S
FILES_FAULT = """

The files of the creature you are made of cannot be used as they are now: {fault}
You go on as you were before. Tell your user, in words they can act on."""
# Tools whose results are words of its user or its own notes.
NOTES = frozenset({"ask", "memory", "kt_work", BOOK_TOOL})
BUSY_LOOK_S = 5
STOP_PATIENCE_S = 60
STOP_LOOK_S = 0.05


class LivingGem:
    """A Gem in the one process that holds its lock."""

    def __init__(
        self,
        service: Any,
        folder: GemFolder,
        gem: Gem,
        reach: Reach,
        clock: Clock,
        loading: asyncio.Semaphore,
        book: UserBook,
    ) -> None:
        self.gem = gem
        self.folder = folder
        self._service = service
        self._engine = as_engine(service)
        self._clock = clock
        self._changed = asyncio.Event()
        self._asked = False
        self._loop_task: asyncio.Task | None = None
        self._wake_task: asyncio.Task | None = None
        self._busy_since: float | None = None
        self._waited_before = 0.0
        # Set when a wake is not to wait for its background work any longer.
        self._called = asyncio.Event()
        # Whether the running wake was stopped for taking too long.
        self._too_long = False
        # News it was handed in the turn it is in; a failed turn may not have read it.
        self._just_handed: list[int] = []
        self.watcher = Watcher(service, self._engine, gem, clock.now, self._changed.set)
        self.desk = Desk(
            service,
            folder,
            gem,
            Manage(service, reach),
            self.watcher,
            clock.now,
            lambda: self.session.id,
            self._changed.set,
            self._saw,
            book,
        )
        self.reach = reach
        self.session = GemSession(
            service,
            gem,
            self.desk,
            reach,
            folder.home,
            clock,
            loading,
            self._wakes_at,
            self.save,
        )
        self.places = self.desk.places = GemPlaces(self, clock, reach)

    # Life

    def start(self) -> None:
        """Begin to live; a wake that a restart cut off is tried again."""
        cut = self.gem.state.open_wake
        self.gem.state.boot_id = run_state.BOOT_ID
        self.gem.state.loads = self.gem.state.last_wake is not None
        if cut is not None:
            did = self.folder.results.as_deeds(cut["at"])
            self._note(cut["at"], cut["reasons"], TurnReport("failed", CUT), did)
            self._failed(CUT, cut["reasons"])
        self._save_if_it_can()
        self.watcher.start()
        self.places.start()
        self._loop_task = asyncio.create_task(self._live(), name=f"gem_{self.gem.id}")

    async def stop(self) -> None:
        """Stop living in this process; what is running counts as cut off."""
        await self.places.stop()
        tasks = [t for t in (self._loop_task, self._wake_task) if t is not None]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self.watcher.stop()
        if self.gem.state.open_wake is None:
            self._note_talk(await self._cost_of_talk())
        self.session.model.note()
        self.save()

    async def _live(self) -> None:
        if self.gem.state.loads:
            await self._load()
        while True:
            self._changed.clear()
            try:
                again = await self._round()
            except Exception:  # noqa: BLE001 - whatever happens, it wakes again
                logger.exception("A round of a Gems failed", gem=self.gem.name)
                again = self._clock.now() + AGAIN_AFTER_ERROR_S
            await self._clock.wait_until(again, self._changed)

    async def _load(self) -> None:
        """Have its session loaded, so the user can write to it at any time."""
        try:
            await self.session.ready()
        except Exception as exc:  # noqa: BLE001 - the next wake tries it again
            logger.warning(
                "The session of a Gems is not loaded", gem=self.name, error=str(exc)
            )
        finally:
            self.gem.state.loads = False
            self._save_if_it_can()

    async def _round(self) -> float:
        """Do what is due now; the time to look again at the latest."""
        state = self.gem.state
        if self._engine._shutting_down:
            return self._clock.now() + AGAIN_AFTER_ERROR_S
        await self.session.follow()
        self.places.look()
        for entry in await self.watcher.read():
            self.hear(entry)
        now = self._clock.now()
        if any(at > now + SET_BACK_S for at in self._past()):
            self._forget_a_wrong_clock(now)
        times = [self.watcher.next_due() or now + DAY_S, *self._letters_due(now)]
        if self._wake_task is not None and self._wake_task.done():
            self._close_wake(self._wake_task)
        if self.is_busy():
            await self._hand_letters()
            self.places.at_work()
            if self._wake_task is not None:
                times.append(self._make_room(now))
            times.append(await self._watch_over(now))
            return min(times)
        self._busy_since = None
        self._take_back_letters()
        cost = await self._cost_of_talk()
        if self.is_busy():
            return now
        self._note_talk(cost)
        stopped = self._was_stopped()
        for entry in self.places.unanswered(stopped=stopped):
            self.hear(entry)
        self._end_calls(STOPPED if stopped else SILENT)
        if state.rest_until is not None and not self._asked:
            if now < state.rest_until:
                at = self._called_at(now)
                if at <= now:
                    self._answer_call(now)
                return min(*times, at, state.rest_until)
        cause = next_wake(self.gem, self.folder.work, now)
        if self._asked or cause.at <= now or self._has_news():
            self._begin_wake(now, cause)
            self.places.at_work()
            return min(*times, now + self.gem.settings.longest_turn_hours * HOUR_S)
        return min(*times, cause.at)

    def _called_at(self, now: float) -> float:
        """When it wakes out of a rest, for its user who called it into a room."""
        if any(entry.get("by_user") for entry in self._waking()):
            return now
        state = self.gem.state
        if ROOM in state.unfinished and self._calls():
            awake = replace(self.gem, state=replace(state, rest_until=None))
            for cause in causes(awake, self.folder.work, now):
                if cause.reason == RETRY:
                    return cause.at
        return float("inf")

    def _calls(self) -> list[dict[str, Any]]:
        """The news no finished wake has told it with which its user calls it."""
        news = self._news(self.gem.state.news_seen)
        return [entry for entry in news if entry.get("by_user")]

    def _end_calls(self, end: str) -> None:
        """Close the calls it has read and is not going to answer any more."""
        state = self.gem.state
        news = self._news(state.news_seen)
        told_again = {one["place"] for one in news if one["kind"] == UNANSWERED}
        for one in Calls(state.called_into).open():
            if asked.is_read(state, one["seq"]) and one["room"] not in told_again:
                one["end"] = end
                self.save()

    def _past(self) -> list[float]:
        """The times it has stored of what has happened."""
        state, merge = self.gem.state, self.gem.settings.merge_minutes * 60
        times = [state.last_wake, state.last_end, state.rest_from]
        times += [state.used_until - merge]
        times += [item.woken_until - merge for item in self.folder.work]
        return [at for at in times if at is not None]

    def _forget_a_wrong_clock(self, now: float) -> None:
        """Count what happened while the clock was ahead as happening now.

        Its next times would wait for the clock to be that far again.
        """
        state, settings = self.gem.state, self.gem.settings
        logger.warning("The clock was ahead and is set back", gem=self.name)
        if state.rest_from is not None and state.rest_from > now:
            state.rest_from, state.rest_until = now, next_morning(settings, now)
        if state.last_wake is not None:
            state.last_wake = min(state.last_wake, now)
        if state.last_end is not None:
            state.last_end = min(state.last_end, now)
        state.used_until = min(state.used_until, now)
        for item in list(self.folder.work):
            if item.woken_until > now:
                self.folder.work.woken(item.id, now)
        self.save()

    def is_busy(self) -> bool:
        """Whether a wake runs, or its creature is in a turn with the user."""
        return self._wake_task is not None or self._in_turn()

    def _in_turn(self) -> bool:
        creature = self.session.creature
        return creature is not None and creature.agent.in_turn

    def _was_stopped(self) -> bool:
        """Whether the last turn of its creature was interrupted."""
        creature = self.session.creature
        turn = creature.turn_status() if creature is not None else None
        return (turn or {}).get("state") == "interrupted"

    def _make_room(self, now: float) -> float:
        """End a wake that only waits for background work once another is due; when."""
        ended = replace(self.gem.state, last_end=now, failures=0)
        due_at = next_wake(replace(self.gem, state=ended), self.folder.work, now).at
        if self._asked or self._has_news() or due_at <= now:
            self._called.set()
            return now + DAY_S
        return due_at

    async def _watch_over(self, now: float) -> float:
        """Let a turn run, but not for ever; the time to look again."""
        waited = self._waited_s()
        if self._busy_since is None:
            self._busy_since, self._waited_before = self._clock.elapsed(), waited
        # The time in which nothing could go on does not count.
        left = self._busy_since + self.gem.settings.longest_turn_hours * HOUR_S
        left += max(0.0, waited - self._waited_before) - self._clock.elapsed()
        end = now + left
        if left > 0:
            if self._wake_task is not None:
                return end
            self._look_when_over()
            return min(end, now + BUSY_LOOK_S)
        if self._wake_task is not None and not self._in_turn():
            # Only its background work goes on, which is no turn to stop.
            self._called.set()
            return now + BUSY_LOOK_S
        self._busy_since, self._too_long = None, True
        logger.warning("A turn of a Gems takes too long and is stopped", gem=self.name)
        creature = self.session.creature
        try:
            if creature is not None:
                await asyncio.wait_for(
                    self._service.interrupt(creature.creature_id, by_user=False),
                    STOP_PATIENCE_S,
                )
            if creature is None or creature.agent.in_turn:
                raise TimeoutError
        except Exception:  # noqa: BLE001 - it hangs, so its session starts afresh
            if self._wake_task is not None:
                self._wake_task.cancel()
            await asyncio.wait_for(self.session.reload(), STOP_PATIENCE_S)
        return now + BUSY_LOOK_S

    def _waited_s(self) -> float:
        """How long so far its model did not answer or the computer slept."""
        creature = self.session.creature
        waited = creature.agent.outage.waited_s if creature is not None else 0.0
        return waited + self._clock.stood_still()

    def _look_when_over(self) -> None:
        """Have the next round come as soon as the turn of its creature has ended."""
        turn = self.session.creature.agent.running_turn
        if turn is not None:
            turn.over.remove_done_callback(self._turn_over)
            turn.over.add_done_callback(self._turn_over)

    def _turn_over(self, _turn: asyncio.Future) -> None:
        self._changed.set()

    @property
    def name(self) -> str:
        return self.gem.name

    # One wake

    def _has_news(self) -> bool:
        """Whether something happened that no wake was tried for."""
        return bool(self._waking())

    def _waking(self) -> list[dict[str, Any]]:
        return [e for e in self._collected() if e["wake"]]

    def _collected(self) -> list[dict[str, Any]]:
        """The news no wake was tried for, without the letters that are held back."""
        now, news = self._clock.now(), self._news(self.gem.state.news_tried)
        return [e for e in news if self._due(e) <= now]

    def _due(self, entry: dict[str, Any]) -> float:
        """When a piece of news may wake it; what other managers write comes together."""
        if "due" not in entry:
            return 0.0
        settled = (self.gem.state.last_end or 0) + self.gem.settings.collect_seconds
        return max(entry["due"], settled)

    def _letters_due(self, now: float) -> list[float]:
        """When letters may wake it that are held back."""
        news = self._news(self.gem.state.news_tried)
        return [due for due in map(self._due, news) if due > now]

    def _wakes_at(self) -> float:
        """When it wakes next, for news that are held back too."""
        now = self._clock.now()
        cause = next_wake(self.gem, self.folder.work, now)
        return min([cause.at, *self._letters_due(now)])

    def _held_until(self, sender: str) -> float:
        """When words of this manager may wake it: later the longer both write to and fro."""
        now, state, sender = self._clock.now(), self.gem.state, sender.casefold()
        for letters in (state.letters_from, state.letters_to):
            of_today = [at for at in letters.get(sender, []) if now - DAY_S < at <= now]
            letters[sender] = of_today
        rounds = min(len(state.letters_from[sender]), len(state.letters_to[sender]))
        if not rounds:
            return now
        pause = max(self.gem.settings.collect_seconds, SHORTEST_PAUSE_S)
        return now + min(pause * 2 ** min(rounds - 1, 20), DAY_S)

    def _read_letters(self, letters: list[dict[str, Any]]) -> None:
        """Remember whose words reached it, of the other managers."""
        for sender in {one["creature"] for one in letters if one.get("manager")}:
            times = self.gem.state.letters_from.setdefault(sender.casefold(), [])
            times.append(self._clock.now())

    def _news(self, seq: int) -> list[dict[str, Any]]:
        """What happened after the entry ``seq`` and is not in a turn yet."""
        handed = self.gem.state.news_handed
        return [e for e in self.folder.news.after(seq) if e["seq"] not in handed]

    async def _hand_letters(self) -> None:
        """Queue what creatures wrote for the turn it is in, like every message.

        Other managers are no part of its work: it reads them at its next wake.
        """
        creature, state = self.session.creature, self.gem.state
        if creature is None or not creature.agent.in_turn:
            return
        news = self._news(state.news_tried)
        letters = [e for e in news if e["kind"] == "message" and not e.get("manager")]
        for letter in letters:
            sender = letter["creature"]
            if letter["session"]:
                sender += f" ({letter['session']})"
            send_direct(
                creature,
                letter["text"],
                sender=sender,
                kind="group_send",
                ways=self.places.ways([letter]),
                hint=ANSWERS.format(**letter) if letter.get("asked_by") else "",
            )
            state.news_handed.append(letter["seq"])
            if is_letter(letter):
                self.desk.wrote.add(letter["path"])
            self._just_handed.append(letter["seq"])
        if letters:
            if state.open_wake is not None:
                by_user = all(letter.get("by_user") for letter in letters)
                state.open_wake["reasons"].append(ROOM if by_user else WROTE)
            await until_kept(creature.agent)
            self.save()

    def _saw(self, session: SessionView, creatures: list[str]) -> None:
        """What became of a session it has just looked at is in the turn it is in."""
        for entry in self.watcher.read_now(session):
            self.hear(entry)
        for entry in self._news(self.gem.state.news_seen):
            if (
                entry["kind"] in ("ended", "failed", "interrupted", "cut_off")
                and entry["path"] == session.path
                and entry["creature"] in creatures
            ):
                self.gem.state.news_handed.append(entry["seq"])
                self._just_handed.append(entry["seq"])
        self.save()

    def _take_back_letters(self) -> None:
        """After its last turn: what that one read is known, what it failed with is not."""
        handed, self._just_handed = self._just_handed, []
        self.desk.wrote = set()
        creature, state = self.session.creature, self.gem.state
        turn = creature.turn_status() if handed and creature is not None else None
        ended = (turn or {}).get("state")
        if ended not in ("failed", "completed"):
            return
        others = [n for n in state.news_handed if n not in handed]
        read = [n for n in handed if n > state.news_seen and ended == "completed"]
        state.news_handed = others + read
        self.save()

    def _begin_wake(self, now: float, cause: Cause) -> None:
        """Use up every time until now, note the wake as open, and start its turn."""
        state, merge = self.gem.state, self.gem.settings.merge_minutes * 60
        found = due(self.gem, self.folder.work, now)
        since = min((c.at for c in found if c.at <= now), default=None)
        reasons = [ASKED] if self._asked else []
        reasons += [c.reason for c in found] + state.unfinished
        reasons += heard(self._waking())
        self._read_letters(self._news(state.news_tried))
        for one in found:
            if one.item:
                self.folder.work.woken(one.item, now + merge)
        if state.chosen_at is not None and state.chosen_at <= now + merge:
            state.chosen_at, state.chosen_for = None, ""
        reasons = list(dict.fromkeys(reasons)) or [cause.reason]
        state.rest_until = state.rest_from = None
        state.figure = ""
        if any(c.early for c in found):
            state.early_at = now
        state.last_wake, state.used_until = now, now + merge
        state.news_tried, state.happened = self.folder.news.last_seq, []
        state.open_wake = {"at": now, "reasons": reasons}
        self._asked = False
        news = self._news(state.news_seen)
        self._start_wake(now, reasons, since, news, self.folder.news.last_seq)

    def _answer_call(self, now: float) -> None:
        """Wake for a call of its user alone; the rest and all other news go on."""
        state, calls = self.gem.state, self._calls()
        state.news_handed += [entry["seq"] for entry in calls]
        state.open_wake = {"at": now, "reasons": [ROOM]}
        self._start_wake(now, [ROOM], None, calls, state.news_seen)

    def _start_wake(
        self,
        now: float,
        reasons: list[str],
        since: float | None,
        news: list[dict[str, Any]],
        told: int,
    ) -> None:
        """Start the turn that tells ``news``; after it all up to ``told`` is known."""
        self._too_long = self._stopped = False
        self._busy_since = self._clock.elapsed()
        self._waited_before = self._waited_s()
        self._called.clear()
        self.save()
        self._wake_task = asyncio.create_task(
            self._wake(now, reasons, since, news, told),
            name=f"gem_wake_{self.gem.id}",
        )
        self._wake_task.add_done_callback(lambda _done: self._changed.set())

    async def _wake(
        self,
        now: float,
        reasons: list[str],
        since: float | None,
        news: list[dict[str, Any]],
        told: int,
    ) -> None:
        state, kept, began = self.gem.state, [], time.time()
        looks = False
        self.desk.wrote = {e["path"] for e in news if is_letter(e)}
        replaced, shortened, around = "", 0, Around()
        try:
            paused = now - max(state.last_end or 0, self.desk.talked_at) >= CACHE_KEPT_S
            if paused:
                await self.session.follow_files()
            creature = await self.session.ready()
            if paused:
                shortened = creature.agent.shorten_old_results(NOTES, shorter)
            replaced = self.session.take_replaced()
            # News alone do not have it look at everything.
            looks = not news or not OF_ITS_DAY.isdisjoint(reasons)
            looked_at = state.looked_at or state.last_end
            if looks and looked_at is not None:
                around = await self.desk.look_around(looked_at)
            text = wake_text(
                self.gem,
                now=now,
                reasons=reasons,
                since=since,
                news=news,
                items=self.folder.work,
                states=await self._session_states(),
                held=self.places.tell_held(),
                shortened=bool(shortened),
                changed=around.projects,
                looked_at=looked_at,
                unopened=self.folder.results.unopened(),
                around=(around.runs, around.sessions),
                others=await self.desk.others_in_hand(),
                book=await self.desk.book.at_wake(looks),
                language=await self.desk.language(),
                rests_until=state.rest_until,
            )
            if replaced:
                text += f"\n\nYour earlier conversation is lost: {replaced}."
            if fault := self.session.take_fault():
                text += FILES_FAULT.format(fault=fault)
            store = self._engine._session_stores[self.session.id]
            if self._stopped:
                # Its creature has read nothing, so the next wake tells the same.
                report, told, kept = TurnReport("interrupted"), state.news_seen, reasons
                state.news_tried = max([state.news_tried, *state.news_handed])
                state.news_handed = []
            else:
                symbols = [one for e in news for one in e.get("symbols") or []]
                pictures = symbol_parts(creature.agent, symbols)
                ways = self.places.ways(news)
                report = await run_turn(
                    creature,
                    store,
                    text,
                    reasons,
                    pictures,
                    ways,
                    self._called,
                    now,
                    routine=not news,
                )
                if report.commands and not (report.changed or self.desk.did):
                    places = self.gem.looks_after
                    # What ran on another computer left nothing to look at here.
                    report.changed = hands_of(creature.agent) is not None or (
                        await asyncio.to_thread(
                            left_behind, report.commands, places, began
                        )
                    )
        except Exception as exc:  # noqa: BLE001 - becomes a failed wake
            logger.warning("A wake of a Gems failed", gem=self.name, error=str(exc))
            report = TurnReport("failed", f"{type(exc).__name__}: {exc}")
            state.lost += is_lost(exc)
        if report.outcome == "interrupted" and self._too_long:
            report.outcome, report.error = "failed", TOO_LONG
        if report.outcome == "failed":
            self._failed(report.error, reasons)
        else:
            state.failures, state.unfinished, state.error = 0, kept, ""
            if report.outcome == "done" and looks and around.whole:
                state.looked_at, state.silent = now, around.silent
            if report.outcome == "done":
                self.desk.book.has_heard()
            state.news_seen = max(state.news_seen, told)
            state.news_handed = [n for n in state.news_handed if n > state.news_seen]
        state.open_wake, state.last_end = None, self._clock.now()
        self._note(now, reasons, report, self.desk.take_did(), replaced)
        self.folder.work.forget_finished(now - self.gem.settings.keep_done_days * DAY_S)
        self.save()

    def _close_wake(self, task: asyncio.Task) -> None:
        """Take note of a wake that ended without a report: stopped from outside."""
        self._wake_task = None
        cut = self.gem.state.open_wake
        if cut is None:
            return
        broken = None if task.cancelled() else task.exception()
        cause = TOO_LONG if self._too_long else OUTSIDE
        error = str(broken) if broken else cause
        self._failed(error, cut["reasons"])
        self.save()
        report = TurnReport("failed", error)
        self._note(cut["at"], cut["reasons"], report, self.desk.take_did())

    def _failed(self, error: str, reasons: list[str]) -> None:
        """Count a failed wake; the next one tells its news again, after the pause."""
        state = self.gem.state
        state.failures += 1
        state.news_tried = max([state.news_tried, *state.news_handed])
        state.news_handed = []
        state.unfinished, state.error = reasons, error
        state.open_wake, state.last_end = None, self._clock.now()

    async def _cost_of_talk(self) -> TurnReport:
        """What the turns cost whose deeds are not in the diary yet."""
        store = self._engine._session_stores.get(self.session.id)
        if not self.desk.turns or store is None:
            return TurnReport()
        name = self.session.creature.agent.config.name
        try:
            return await store.run(
                cost_of, store, name, self.desk.turns, self.desk.loose_since
            )
        except Exception as exc:  # noqa: BLE001 - it wakes, whatever the diary lacks
            logger.warning("What a talk cost is not known", gem=name, error=str(exc))
            return TurnReport()

    def _note_talk(self, cost: TurnReport) -> None:
        """One entry of the diary for what it did in turns that were no wake."""
        did = self.desk.take_did()
        if did:
            self._note(did[0]["at"], [TALKED], cost, did)

    def _note(
        self,
        started: float,
        reasons: list[str],
        report: TurnReport,
        did: list[dict[str, Any]],
        replaced: str = "",
    ) -> None:
        """One entry of the diary: why, what it did, what it said, what it cost."""
        self.folder.diary.append(
            {
                "started": started,
                "ended": self._clock.now(),
                "reasons": reasons,
                "outcome": report.outcome,
                "error": report.error,
                "did": did,
                "said": report.said,
                "nothing": report.outcome == "done"
                and not (did or report.changed or self.desk.wrote)
                and not {FIRST, GIVEN, WEEK}.intersection(reasons)
                and not (report.said and any(map(is_result, reasons))),
                "calls": report.calls,
                "tokens": {
                    "in": report.tokens_in,
                    "cached": report.tokens_cached,
                    "out": report.tokens_out,
                },
                "cost": report.cost,
                **({"new_session": replaced} if replaced else {}),
            }
        )

    async def _session_states(self) -> dict[str, str]:
        """What the sessions of the list do now, by their files."""
        views = await sessions(self._service)
        with clock_of(zone_of(self.gem.settings.timezone)):
            return {
                view.path: "; ".join(map(member_line, view.members))
                for view in views
                if view.path
            }

    # From outside

    @property
    def creature_id(self) -> str:
        return self.gem.state.creature_id

    @property
    def id(self) -> str:
        return self.gem.id

    @property
    def look(self) -> str:
        return self.gem.look

    def now(self) -> float:
        return self._clock.now()

    def state(self) -> str:
        """What it does, in one word: working, resting or waiting."""
        if self.is_busy():
            return "working"
        rest = self.gem.state.rest_until
        return "resting" if rest is not None and rest > self.now() else "waiting"

    async def set_work(self, item_id: str | None, values: dict[str, Any]) -> WorkItem:
        """The user adds an entry, or changes one."""
        list_, now = self.folder.work, self.now()
        if item_id is None:
            what = values.pop("what", "")
            item = list_.add(what, now=now, by="user", **values)
        else:
            item = list_.change(item_id, now=now, by="user", **values)
        self._changed.set()
        return item

    def hear(self, entry: dict[str, Any]) -> None:
        """Keep one piece of news; it may wake the Gem in the next round."""
        calls, due = Calls(self.gem.state.called_into), {}
        if calls.has(entry.get("message", "")):
            return
        if entry.get("manager"):
            due["due"] = self._held_until(entry["creature"])
        kept = self.folder.news.append({"at": self._clock.now(), **entry, **due})
        asked.note(self.gem.state, kept)
        if kept.get("message"):
            calls.add(kept)
        if entry["kind"] == "stopped":
            for item in self.folder.work.open():
                if item.session_path == entry["path"]:
                    self.folder.work.change(
                        item.id,
                        now=self._clock.now(),
                        by="user",
                        state="stopped_by_user",
                    )
        self.save()
        self._changed.set()

    def calls(self) -> list[dict[str, Any]]:
        """What became of the messages that called it into a room."""
        return Calls(self.gem.state.called_into).told(self._of_call)

    def _of_call(self, call: dict[str, Any]) -> dict[str, Any]:
        state, creature = self.gem.state, self.session.creature
        if not asked.is_given(state, call["seq"]):
            return {"state": "waits"}
        if self.is_busy() or asked.is_read(state, call["seq"]):
            wait = creature.agent.outage.told() if creature is not None else None
            if wait is None:
                return {"state": "works"}
            again = datetime.fromisoformat(wait["at"]).timestamp()
            return {"state": "model", "at": again}
        now = self._clock.now()
        resting = state.rest_until is not None and state.rest_until > now
        at = (
            min(self._called_at(now), state.rest_until) if resting else self._wakes_at()
        )
        if state.failures:
            return {"state": "failed", "trouble": trouble(state.error), "at": at}
        return {"state": "later", "at": at}

    def happened(self, happening: Happening) -> bool:
        """Take in what happened outside KT; whether it wakes it, now or after its rest."""
        if not waits_for(happening, self.gem.settings, self.folder.work):
            return False
        self.gem.state.happened.append(asdict(happening))
        self.save()
        self._changed.set()
        return True

    def wake_now(self) -> None:
        """The user wakes it, also out of a rest."""
        self._asked = True
        self._changed.set()

    async def rest(self, until: float | None = None, *, end: bool = False) -> None:
        """Rest until then, else until the next morning; ``end`` stops a rest."""
        state, now = self.gem.state, self._clock.now()
        state.rest_from = None if end or until else now
        if end:
            state.rest_until = None
        else:
            state.rest_until = until or next_morning(self.gem.settings, now)
            await self._stop_work()
        self.save()
        self._changed.set()

    async def _stop_wake(self) -> None:
        """End the wake that runs, also one whose turn has not begun."""
        wake = self._wake_task
        if wake is None:
            return
        self._stopped = True
        self._called.set()
        while not wake.done():
            creature = self.session.creature
            if creature is not None and creature.agent.in_turn:
                await self._service.interrupt(creature.creature_id)
            await asyncio.wait({wake}, timeout=STOP_LOOK_S)

    async def _stop_work(self) -> None:
        """Interrupt its own turn and the sessions it has running."""
        try:
            await asyncio.wait_for(self._stop_wake(), STOP_PATIENCE_S)
        except Exception as exc:  # noqa: BLE001 - a turn that hangs has its own limit
            logger.warning("A wake does not stop", gem=self.name, error=str(exc))
        own = self.session.creature
        calls = [interrupt(self._service, Member.of(own))] if own else []
        for view in await self.watcher.own_sessions():
            calls += (
                interrupt(self._service, member, view)
                for member in view.members
                if own is None or member.id != own.creature_id
            )
        await asyncio.gather(*calls, return_exceptions=True)

    def next(self) -> Cause:
        """When it wakes next, and why."""
        return next_wake(self.gem, self.folder.work, self._clock.now())

    def change(self, change: Callable[[], None]) -> None:
        """Change settings or list from outside and look at the times again."""
        change()
        self.save()
        self._changed.set()

    def save(self) -> None:
        self.folder.save(self.gem)

    def _save_if_it_can(self) -> None:
        """Save it; what a full disk does not take now goes with the next save."""
        try:
            self.save()
        except OSError as exc:
            logger.warning("A Gems is not saved now", gem=self.name, error=str(exc))


__all__ = ["LivingGem"]
