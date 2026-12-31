"""One Symbiont in the server that listens for it."""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from typing import Any, NamedTuple

from kohakuterrarium.builtins.tools.ask.outside import ask_from_outside
from kohakuterrarium.builtins.tools.ask.shown import Shelf
from kohakuterrarium.core.turn import ReplyCapture
from kohakuterrarium.errors import InvalidRequestError, KTError, NotFoundError
from kohakuterrarium.external.again import LOOK_BACK, told_again
from kohakuterrarium.external.hearing import WAIT_AT_MOST, Hearing
from kohakuterrarium.session.files import kept_path
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.manage import letters
from kohakuterrarium.studio.manage.caller import Caller, Outcome, Reach
from kohakuterrarium.studio.manage.letters import LETTER_CHARS
from kohakuterrarium.studio.manage.look import creature_state, cut
from kohakuterrarium.studio.manage.manage import Manage
from kohakuterrarium.studio.manage.point.seen import looked_at
from kohakuterrarium.studio.manage.record.calls import SILENT, Calls
from kohakuterrarium.studio.manage.send import speak, waits_for
from kohakuterrarium.studio.manage.targets import saved_file
from kohakuterrarium.studio.manage.views import Member, meant, sessions
from kohakuterrarium.studio.manage.watch.read import AT_REST
from kohakuterrarium.studio.manage.watch.watcher import Watcher
from kohakuterrarium.studio.symbionts import given
from kohakuterrarium.studio.symbionts.approvals import decide
from kohakuterrarium.studio.symbionts.book import SymbiontBook
from kohakuterrarium.studio.symbionts.messages import as_message, is_own
from kohakuterrarium.studio.symbionts.questions import SymbiontDesk
from kohakuterrarium.studio.symbionts.record import Symbiont, SymbiontFolder
from kohakuterrarium.studio.symbionts.tools import tools
from kohakuterrarium.terrarium.guest.given import read_at
from kohakuterrarium.terrarium.guest.seat import LEAVES_AFTER as AWAY_AFTER
from kohakuterrarium.terrarium.guest.talk import NO_TEXT, answer_text
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.clock import Clock

logger = get_logger(__name__)

DAY_S = 86400
AGAIN_AFTER_ERROR_S = 60
#: Contact is written to disk this often at most.
_SAVE_EVERY_S = 60
#: The news after which a creature gives no answer any more.
_ENDS = frozenset({"ended", "failed", "interrupted", "cut_off", "stopped", "gone"})


class _Asked(NamedTuple):
    """A question to a creature elsewhere: its entry, and where the creature is."""

    entry: int
    path: str
    session: str
    creature: str


class SymbiontGoneError(KTError):
    """It was sent away, or the engine it worked in was replaced."""


class LivingSymbiont:
    """Answers the requests of one outside agent and collects its news meanwhile."""

    def __init__(
        self,
        service: Any,
        folder: SymbiontFolder,
        symbiont: Symbiont,
        reach: Reach,
        clock: Clock,
    ) -> None:
        self.symbiont = symbiont
        self.folder = folder
        self._service = service
        self._engine = as_engine(service)
        self._reach = reach
        self._clock = clock
        self._changed = asyncio.Event()
        self._arrived = asyncio.Event()
        self._gone = False
        self.hearing = Hearing(clock.now, symbiont.state.last_seen)
        self._saved_at = 0.0
        self._loop_task: asyncio.Task | None = None
        self._answers: set[asyncio.Task] = set()
        # Whom it asked on other machines, by id.
        self._asked_there: dict[str, _Asked] = {}
        # Answers it was handed: file, creature and text, as news would quote them.
        self._answered: list[tuple[str, str, str]] = []
        self._manage = Manage(service, reach)
        self.watcher = Watcher(
            service, self._engine, symbiont, clock.now, self._changed.set
        )
        self.questions = SymbiontDesk(folder, self._add)
        self._book = SymbiontBook(folder, self.watcher, clock.now, self._add)

    # Life

    def start(self) -> None:
        self.watcher.start()
        self._loop_task = asyncio.create_task(
            self._listen_on(), name=f"symbiont_{self.symbiont.id}"
        )

    async def stop(self) -> None:
        """Stop listening in this process; whoever waits is told to come again."""
        self._gone = True
        self._announce()
        tasks = [*self._answers, *([self._loop_task] if self._loop_task else [])]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self.watcher.stop()
        self.save()

    async def _listen_on(self) -> None:
        while True:
            self._changed.clear()
            now = self._clock.now()
            try:
                for entry in await self._as_answers(await self.watcher.read()):
                    self.hear(entry)
                again = self.watcher.next_due() or now + DAY_S
                if self._engine._shutting_down:
                    again = now + AGAIN_AFTER_ERROR_S
            except Exception:  # noqa: BLE001 - it goes on listening
                logger.exception("News of a Symbiont failed", symbiont=self.name)
                again = now + AGAIN_AFTER_ERROR_S
            await self._clock.wait_until(again, self._changed)

    # Who it is

    @property
    def id(self) -> str:
        return self.symbiont.id

    @property
    def name(self) -> str:
        return self.symbiont.name

    @property
    def look(self) -> str:
        """None: KT draws the agents from outside by their name."""
        return ""

    @property
    def is_waiting(self) -> bool:
        """Whether a message reaches it at once."""
        return self.hearing.now

    @property
    def is_here(self) -> bool:
        """Whether it was heard of lately."""
        silent = self._clock.now() - self.symbiont.state.last_seen
        return self.is_waiting or silent <= AWAY_AFTER

    def _seen(self) -> None:
        now = self._clock.now()
        self.symbiont.state.last_seen = now
        if now - self._saved_at >= _SAVE_EVERY_S:
            self.save()

    def save(self) -> None:
        self._saved_at = self._clock.now()
        self.folder.save(self.symbiont)

    # What comes in

    def _add(self, entry: dict[str, Any]) -> dict[str, Any]:
        entry = self.folder.timeline.append({"at": self._clock.now(), **entry})
        self.save()
        return entry

    def _announce(self) -> None:
        self._arrived.set()
        self._arrived = asyncio.Event()

    def hear(self, entry: dict[str, Any]) -> None:
        """Take in one piece of news; one it had as an answer is left out."""
        key = (entry.get("path"), entry.get("creature"), entry.get("text"))
        if entry["kind"] == "ended" and key in self._answered:
            self._answered.remove(key)
            self.save()
            return
        calls = Calls(self.symbiont.state.called_into)
        if calls.has(entry.get("message", "")):
            return
        kept = self._add(entry)
        if kept.get("message"):
            calls.add(kept)
            self.save()
        if entry["kind"] == "stopped":
            for item in self.folder.work.open():
                if item.session_path == entry["path"]:
                    self.folder.work.change(
                        item.id,
                        now=self._clock.now(),
                        by="user",
                        state="stopped_by_user",
                    )
        self._announce()

    def calls(self) -> list[dict[str, Any]]:
        """What became of the messages that called it into a room."""
        calls = Calls(self.symbiont.state.called_into)
        if self.is_waiting:
            # It listens again, so what it was handed before is done.
            for one in calls.open():
                if self._is_heard(one["seq"]):
                    one["end"] = SILENT
        return calls.told(self._of_call)

    def _of_call(self, call: dict[str, Any]) -> dict[str, Any]:
        if not self.is_here:
            return {"state": "away"}
        return {"state": "works" if self._is_heard(call["seq"]) else "waits"}

    def _is_heard(self, seq: int) -> bool:
        return seq <= self.symbiont.state.heard

    async def user_says(
        self, text: str, files: Sequence[dict[str, Any]] = ()
    ) -> dict[str, Any]:
        """Words of the user from its page, with the session they looked at before.

        ``files`` are message parts with pictures and files, see :func:`given.keep`.
        """
        if not text.strip() and not files:
            raise InvalidRequestError("The message is empty.")
        said = {"kind": "user", "wake": True, "text": text}
        if files:
            said["files"] = await asyncio.to_thread(given.keep, self.folder, files)
        if asked := self.questions.named_open():
            said["may_answer"] = asked
        if seen := await looked_at(self._service):
            said["looked_at"] = seen
        return self._from_user(self._add(said))

    def user_answers(
        self, question: str, action: str, values: dict[str, Any]
    ) -> dict[str, Any]:
        """The answer of the user to something it asked."""
        return self._from_user(self.questions.answer(question, action, values))

    def _from_user(self, entry: dict[str, Any]) -> dict[str, Any]:
        self.user_read(entry["seq"])
        self._announce()
        return entry

    def user_read(self, seq: int) -> None:
        """The user has looked at the timeline up to the entry ``seq``."""
        last = min(seq, self.folder.timeline.last_seq)
        if last > self.symbiont.state.read:
            self.symbiont.state.read = last
            self.save()

    # What it asks for

    async def handle(self, verb: str, body: dict[str, Any]) -> dict[str, Any]:
        """Run one request; it counts as contact."""
        handler = _VERBS.get(verb)
        if handler is None:
            raise InvalidRequestError(f"Unknown request {verb!r}.")
        self._seen()
        try:
            return await handler(self, body)
        finally:
            self._seen()

    def cursor(self) -> dict[str, int]:
        """The point after everything that is in the timeline now."""
        return {"seq": self.folder.timeline.last_seq}

    async def _wait(self, body: dict[str, Any]) -> dict[str, Any]:
        """What came after the cursor, as soon as something is worth waking for."""
        cursor = body.get("cursor")
        if not isinstance(cursor, dict):
            raise InvalidRequestError("wait needs the point to read from.")
        seq = int(cursor.get("seq") or 0)
        timeout = min(float(body.get("timeout") or 0.0), WAIT_AT_MOST)
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        name, stays = str(body.get("name") or ""), bool(body.get("stays"))
        with self.hearing.listening(name, stays=stays) as this:
            while True:
                arrived = self._arrived
                if self._gone:
                    raise SymbiontGoneError
                if this.gone:
                    return {"messages": [], "cursor": cursor}
                found = [e for e in self.folder.timeline.after(seq) if not is_own(e)]
                if any(e.get("wake") for e in found) or timeout <= 0:
                    this.news, after = bool(found), self.cursor()
                    if (
                        not body.get("peek")
                        and after["seq"] > self.symbiont.state.heard
                    ):
                        self.symbiont.state.heard = after["seq"]
                        self.save()
                    messages = await self._told(found)
                    return {"messages": messages, "cursor": after}
                left = deadline - loop.time()
                if left <= 0:
                    this.full = timeout >= WAIT_AT_MOST
                    # What wakes nobody stays unread for the next request.
                    return {"messages": [], "cursor": cursor}
                try:
                    await asyncio.wait_for(arrived.wait(), left)
                except asyncio.TimeoutError:
                    continue

    async def _hang_up(self, body: dict[str, Any]) -> dict[str, Any]:
        """End the ``wait`` with this ``name``, whose client is gone."""
        self.hearing.hung_up(str(body["name"]))
        self._arrived.set()
        self._arrived = asyncio.Event()
        return {}

    async def _read(self, body: dict[str, Any]) -> dict[str, Any]:
        """Its own timeline, or with ``at`` what was said in a session."""
        last = body.get("last")
        if at := str(body.get("at") or ""):
            args = {"at": at, **({"last": last} if last else {})}
            return _words(await self._run("kt_look", args))
        entries, after = self.folder.timeline.after(0), body.get("after")
        if after is not None:
            entries = [e for e in entries if e["at"] > float(after)]
        if last is not None:
            entries = entries[-max(1, int(last)) :]
        return {"messages": await self._told(entries)}

    async def _told(self, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The entries as it reads them, with the place of each file."""

        def told(entry: dict[str, Any]) -> dict[str, Any]:
            lines, files = given.named(self.folder, entry)
            if lines:
                text = "\n".join(filter(None, [entry["text"], lines]))
                entry = {**entry, "text": text}
            return {**as_message(entry, self.name), "files": files}

        return await asyncio.to_thread(lambda: [told(entry) for entry in entries])

    async def _file(self, body: dict[str, Any]) -> dict[str, Any]:
        """A part of a file it was given, for one that cannot open its place."""
        file, at = str(body.get("file") or ""), read_at(body)
        return await asyncio.to_thread(given.piece, self.folder, file, at)

    async def _again(self, body: dict[str, Any]) -> dict[str, Any]:
        read = await self._read({"last": LOOK_BACK})
        work = (await self._run("kt_work", {})).text if self.folder.work.open() else ""
        return told_again(read["messages"], body, work)

    async def _who(self, body: dict[str, Any]) -> dict[str, Any]:
        found = [
            {
                "name": view.word,
                "title": view.title,
                "folder": view.folder,
                "machine": view.folder_on,
                "creatures": [
                    {"name": one.name, "state": _state(one)} for one in view.members
                ],
            }
            for view in await sessions(self._service)
            if not view.is_studios
        ]
        others = [n for n in letters.names(self._engine) if n != self.name]
        return {
            "you": {"name": self.name, "whole_kt": True},
            "sessions": found,
            "managers": others,
        }

    async def _send(self, body: dict[str, Any]) -> dict[str, Any]:
        to, text = str(body.get("to") or "").strip(), str(body.get("text") or "")
        if body.get("ask"):
            return await self._ask(to, text)
        args = {"to": to, "text": text}
        if reply := body.get("reply_to"):
            args["reply_to"] = str(reply)
        outcome = await self._run("kt_send", args)
        return {**_words(outcome), "to": to}

    async def _ask(self, to: str, text: str) -> dict[str, Any]:
        """Write to one creature; its written answer comes back as a message."""
        if not to or not text.strip():
            raise InvalidRequestError("Say whom you ask, and what.")
        target = await self._manage.targets.resolve(to)
        view, member = target.view, target.member
        if member is None:
            raise InvalidRequestError("Ask one creature, not a channel.")
        reply = ReplyCapture()
        if member.creature is None:
            self.watcher.follow(view.path, always=False, view=view)
        said = await speak(
            self._service, self._caller(), view, member, text, reply=reply
        )
        asked = self._add(
            {
                "kind": "did",
                "do": "asked",
                "session": view.word,
                "creature": member.name,
                "text": text,
            }
        )
        if member.creature is None:
            # The end of its turn brings the answer; see :meth:`_as_answers`.
            self._asked_there[member.id] = _Asked(
                asked["seq"], view.path, view.word, member.name
            )
        else:
            task = asyncio.create_task(self._answer(target, reply, asked["seq"]))
            self._answers.add(task)
            task.add_done_callback(self._answers.discard)
        sent = {"id": str(asked["seq"]), "to": f"{view.word}/{member.name}"}
        if said.held_for:
            sent["text"] = f"{member.name} {waits_for(said.held_for)}"
        return sent

    async def _ask_user(self, body: dict[str, Any]) -> dict[str, Any]:
        """Put a question or finished work to the user."""
        desk = self.questions
        return await ask_from_outside(body, desk, Shelf(keep=desk.keep), desk.put)

    async def _answer(self, target: Any, reply: ReplyCapture, asked: int) -> None:
        text = await answer_text(reply)
        path, name = target.view.path, target.member.name
        if path in self.symbiont.state.follows:
            quoted = cut(text, self.symbiont.settings.quote_chars)
            self._answered = [*self._answered, (path, name, quoted)][-20:]
        self.hear(
            {
                "kind": "answer",
                "wake": True,
                "session": target.view.word,
                "creature": name,
                "text": text,
                "reply_to": str(asked),
            }
        )

    async def _as_answers(self, news: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The news, with whole answers for whom it asked on another machine."""
        paths = {entry["path"] for entry in news if entry["kind"] in _ENDS}
        paths &= {asked.path for asked in self._asked_there.values()}
        if not paths:
            return news
        views = await sessions(
            self._service, only=paths, exchanges=1, limit=LETTER_CHARS
        )
        there = {member.id: member for view in views for member in view.members}
        for creature_id, asked in list(self._asked_there.items()):
            member = there.get(creature_id)
            busy = member and (member.waits or member.turn.get("state") not in AT_REST)
            if asked.path not in paths or busy:
                continue
            del self._asked_there[creature_id]
            last = member.exchanges(1) if member else []
            news = [
                one
                for one in news
                if (one["kind"], one["path"], one.get("creature"))
                != ("ended", asked.path, asked.creature)
            ]
            news.append(
                {
                    "kind": "answer",
                    "wake": True,
                    "session": asked.session,
                    "creature": asked.creature,
                    "text": (last[-1]["reply"] if last else "") or NO_TEXT,
                    "reply_to": str(asked.entry),
                }
            )
        return news

    async def _listen(self, body: dict[str, Any]) -> dict[str, Any]:
        """Hear from a session, running or saved, or no more."""
        name, on = str(body.get("channel") or "").strip(), bool(body.get("on"))
        view = meant(await sessions(self._service), name)
        path = view.path if view is not None else ""
        if not path:
            saved = await saved_file(self._reach, name)
            path = await asyncio.to_thread(kept_path, saved or "")
        if not path:
            raise NotFoundError(f"No session is called {name!r}.")
        if on:
            self.watcher.follow(path, always=True, view=view)
        else:
            self.watcher.unfollow(path)
        self.save()
        return {"session": name, "listening": on}

    async def _decide(self, body: dict[str, Any]) -> dict[str, Any]:
        to, allow = str(body.get("to") or ""), bool(body.get("allow"))
        outcome = await decide(self._service, self._caller(), to, allow)
        self._note(outcome)
        return _words(outcome)

    async def _tools(self, body: dict[str, Any]) -> dict[str, Any]:
        return {"tools": tools()}

    async def _call(self, body: dict[str, Any]) -> dict[str, Any]:
        args = body.get("args") or {}
        if not isinstance(args, dict):
            raise InvalidRequestError("The arguments of a tool are a JSON object.")
        outcome = await self._run(str(body.get("tool") or ""), args)
        return {"text": outcome.text, "failed": outcome.failed}

    # How it acts

    def _caller(self) -> Caller:
        return Caller("symbiont", self.symbiont.id, self.name)

    @property
    def creature_id(self) -> str:
        """None: it runs outside KT."""
        return ""

    async def _run(self, tool: str, args: dict[str, Any]) -> Outcome:
        outcome = await self._manage.call(self._caller(), tool, args, book=self._book)
        self._note(outcome)
        return outcome

    def _note(self, outcome: Outcome) -> None:
        """Record what an operation changed; a change of a session in its words."""
        if room := outcome.room:
            calls = Calls(self.symbiont.state.called_into)
            calls.answered(room["room"], room["held_for"], self._is_heard)
        if not outcome.did:
            return
        did = dict(outcome.did)
        place = did.pop("at", "")
        if place:
            did |= {"place": place, "text": outcome.text}
        self._add({"kind": "did", **did})


def _state(member: Member) -> str:
    """What a creature does, and where when that is another machine."""
    state = creature_state(member)
    if not member.machine:
        return state
    away = f"{member.machine} is away, was " if member.away else ""
    return f"{away}{state}" if away else f"on {member.machine}: {state}"


def _words(outcome: Outcome) -> dict[str, Any]:
    """The words of an operation that has a command of its own."""
    if outcome.failed:
        raise InvalidRequestError(outcome.text)
    return {"text": outcome.text}


_Handler = Callable[[LivingSymbiont, dict[str, Any]], Awaitable[dict[str, Any]]]
_VERBS: dict[str, _Handler] = {
    "who": LivingSymbiont._who,
    "send": LivingSymbiont._send,
    "ask_user": LivingSymbiont._ask_user,
    "wait": LivingSymbiont._wait,
    "hang_up": LivingSymbiont._hang_up,
    "read": LivingSymbiont._read,
    "again": LivingSymbiont._again,
    "file": LivingSymbiont._file,
    "listen": LivingSymbiont._listen,
    "decide": LivingSymbiont._decide,
    "tools": LivingSymbiont._tools,
    "call": LivingSymbiont._call,
}


__all__ = ["AWAY_AFTER", "LivingSymbiont", "SymbiontGoneError"]
