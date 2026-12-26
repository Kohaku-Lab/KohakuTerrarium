"""Send one place its share of the outbox, in order, every message once."""

import asyncio
import time
from dataclasses import replace
from typing import Any

from kohakuterrarium.modules.chat_app.abilities import FILES
from kohakuterrarium.modules.chat_app.base import (
    ChatApp,
    ChatProblem,
    ChatRefused,
    MessageRefused,
    NotNow,
    Outgoing,
)
from kohakuterrarium.stickers import shelf
from kohakuterrarium.stickers.picture import file_to_send
from kohakuterrarium.studio.chat.pieces import outgoing
from kohakuterrarium.studio.chat.record import ChatRecord, Link, Place
from kohakuterrarium.studio.chat.texts import MORE_WAITS, NOT_ACCEPTED, language_of
from kohakuterrarium.studio.chat.writing import Writing
from kohakuterrarium.utils.file.entry_log import EntryLog
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.page_links import links_as_words

logger = get_logger(__name__)

FIRST_WAIT_S = 3.0
LONGEST_WAIT_S = 300.0
REFUSED_WAIT_S = 600.0
# What waited longer than this says when it was written.
LATE_S = 600.0
# So long the end of an answer that breaks off may take when KT stops.
LEAVE_OFF_S = 3.0


class Delivery:
    """The sending side of one place.

    A message whose fate is unknown, after a crash or a lost answer, is looked for in
    the place before it is sent again. What cannot be sent at present waits here in its
    order; texts that waited go out together, as an app may take only a few messages.
    """

    def __init__(
        self,
        app: ChatApp,
        link: Link,
        place: Place,
        outbox: EntryLog,
        record: ChatRecord,
    ) -> None:
        self.place = place
        # Why nothing goes out: until the user does something, or only at present.
        self.problem: ChatProblem | None = None
        self.waits: ChatProblem | None = None
        # The last entry the app will never take, and what it said.
        self.refused: tuple[int, str] = (0, "")
        # The newest message known in the place.
        self.newest = place.seen
        self._app = app
        self._link = link
        self._outbox = outbox
        self._record = record
        self._look = asyncio.Event()
        # Set after every attempt; whether the last one broke without an answer.
        self._tried = asyncio.Event()
        self._failed = False
        # Whether the next entry goes out without those after it.
        self._alone = False
        # The answer that is being written, and whether nothing more comes of it.
        self._writing = Writing(app, place)
        self._over = False
        self._task = asyncio.create_task(self._run(), name=f"chat_send_{place.key}")

    def look(self) -> None:
        """There may be something to send, or the place may take messages again."""
        self._look.set()

    def writes(self, text: str) -> None:
        """An answer is being written; it appears when nothing stands before it."""
        self._writing.grows(text)
        self._look.set()

    def leave_off(self) -> None:
        """The turn is over: what is shown and was not completed ends as it is."""
        self._over = True
        self._writing.over()
        self._look.set()

    async def tried(self, seq: int) -> None:
        """Wait until the entry ``seq`` is dealt with, or something before it is stuck."""
        while self.place.sent < seq:
            self._tried.clear()
            await self._tried.wait()
            if self.problem or self.waits or self._failed:
                return

    def waiting(self) -> list[dict[str, Any]]:
        """What is still to be sent there, oldest first."""
        return [
            entry
            for entry in self._outbox.after(self.place.sent)
            if self.place.key in entry["places"]
            and (self._app.shows_user or not entry["user"])
        ]

    async def stop(self) -> None:
        self._task.cancel()
        await asyncio.gather(self._task, return_exceptions=True)
        try:
            await asyncio.wait_for(self._end_writing(), LEAVE_OFF_S)
        except asyncio.TimeoutError:
            logger.debug("An answer that broke off was not ended")

    async def _run(self) -> None:
        wait = FIRST_WAIT_S
        while True:
            self._look.clear()
            entry = self._next()
            if entry is None:
                self._tried.set()
                if self._over:
                    await self._end_writing()
                await self._writing.show()
                await self._look.wait()
                continue
            if self._over and not self._is_completed():
                await self._end_writing()
            again: float | None = None
            try:
                await self._send(entry)
                self.problem = self.waits = None
                self._failed, wait = False, FIRST_WAIT_S
                self._tried.set()
                continue
            except NotNow as exc:
                self._stuck()
                self.problem, self.waits, again = None, exc.problem, exc.again_in
            except MessageRefused as exc:
                logger.warning("A chat app refuses one message", error=exc.message)
                if "until" in entry and entry["until"] != entry["seq"]:
                    # One of several: only that one is left out.
                    self._alone, self.place.parts = True, 0
                    self.place.sending = None
                    continue
                self.refused = (entry["seq"], exc.message)
                await self._pass_over(entry)
                self._tried.set()
                continue
            except ChatRefused as exc:
                self._stuck()
                self.problem, self.waits = exc.problem, None
                again = REFUSED_WAIT_S
                logger.warning("A chat app refuses a message", error=exc.message)
            except Exception as exc:  # noqa: BLE001 - it is sent later
                logger.warning("A chat message was not sent", error=str(exc))
                self._failed = True
                self._tried.set()
                again, wait = wait, min(wait * 2, LONGEST_WAIT_S)
                await asyncio.sleep(again)
                continue
            self._tried.set()
            try:
                await asyncio.wait_for(self._look.wait(), again)
            except asyncio.TimeoutError:
                continue

    def _next(self) -> dict[str, Any] | None:
        """The next entry for this place, with those that go out together with it."""
        place, waiting = self.place, self.waiting()
        if not waiting:
            if self._outbox.last_seq > place.sent:
                place.sent, place.parts = self._outbox.last_seq, 0
            if place.held_since:
                if place.held_told or time.time() - place.held_since > LATE_S:
                    place.came_late = place.held_since
                place.held_since, place.held_told = 0, False
                self._record.save()
            return None
        first = waiting[0]
        if place.held_since and not (place.parts or place.sending):
            before = time.time() - LATE_S
            until = first["seq"] if self._alone else self._together(waiting, before)
            place.batch = {"until": until, "dated": before}
        if not (batch := place.batch):
            return first
        together = [entry for entry in waiting if entry["seq"] <= batch["until"]]
        texts = [_dated(entry, batch["dated"]) for entry in together]
        return {
            **first,
            "text": "\n\n".join(texts),
            "quiet": together[-1].get("quiet", False),
            "until": batch["until"],
        }

    def _together(self, waiting: list[dict[str, Any]], before: float) -> int:
        """The last one of the plain texts at the front that fit into one message."""
        first, length = waiting[0], 0
        until = first["seq"]
        for entry in waiting:
            length += len(_dated(entry, before)) + 2
            if not _is_plain(entry) or entry["user"] != first["user"]:
                break
            if length > self._app.text_limit:
                break
            until = entry["seq"]
        return until

    def _done(self, entry: dict[str, Any]) -> None:
        """This entry, and those that went out together with it, are dealt with."""
        place = self.place
        place.sent, place.parts = entry.get("until", entry["seq"]), 0
        place.sending = place.batch = None
        self._alone = False
        self._record.save()

    def _begin_next(self, entry: dict[str, Any], written: str) -> None:
        """``entry`` is there, and what was ``written`` when it was sent belongs to it.

        What came since then is of the answer after it. A message of the user completes none.
        """
        wanted, said = self._writing.wanted, links_as_words(entry["text"])
        if not entry["user"] and (wanted == written or said.startswith(wanted)):
            self._writing.over()
        self._writing = self._writing.following()

    def _is_completed(self) -> bool:
        """Whether something that waits is the whole of the answer that is shown."""
        shown = self._writing.text
        return any(
            not entry["user"] and links_as_words(entry["text"]).startswith(shown)
            for entry in self.waiting()
        )

    async def _end_writing(self) -> None:
        """Nothing completes the answer that is shown: it ends where it is."""
        writing, place = self._writing, self.place
        self._writing, self._over = writing.following(), False
        if not writing.id:
            return
        message = Outgoing(
            writing.text,
            quiet=True,
            last=place.heard,
            last_at=place.heard_at,
            draft=writing.id,
        )
        try:
            key = f"{self._link.id}-{writing.id}"
            self.newest = await self._app.send(place.target, message, key)
            place.has_said(self.newest, message.text)
        except Exception as exc:  # noqa: BLE001 - it is there, only not ended
            logger.debug("An answer that broke off was not ended", error=str(exc))

    async def _send(self, entry: dict[str, Any]) -> None:
        place, seq = self.place, entry["seq"]
        if reaction := entry.get("react"):
            await self._react(reaction)
            self._done(entry)
            return
        text, pictures = await self._stickers(entry)
        writing, waiting = self._writing, self.waiting()
        written = writing.wanted
        answers = not (entry["user"] or entry.get("reply_to") or place.parts)
        messages = outgoing(
            self._app,
            text,
            speaker=self._link.owner_name or "You" if entry["user"] else "",
            files=[*(entry.get("files") or ()), *pictures],
            quiet=entry.get("quiet", False),
            reply_to=entry.get("reply_to", ""),
            last=place.heard,
            last_at=place.heard_at,
            whole=self._record.path.parent / "long" / f"message-{seq}.md",
            begun=writing.text if answers else "",
        )
        if answers and writing.id and messages[:1]:
            if messages[0].text.startswith(writing.text):
                messages[0] = replace(messages[0], draft=writing.id)
        until = entry.get("until", seq)
        later = any(one["seq"] > until for one in waiting)
        interim = all(one.get("quiet") for one in waiting)
        more = MORE_WAITS[language_of(text, self._link.language)]
        while place.parts < len(messages):
            message, part = messages[place.parts], place.parts
            waits = later or part + 1 < len(messages)
            message = replace(message, interim=interim, if_last=more if waits else "")
            unclear = place.sending
            sent = ""
            if unclear and (unclear["seq"], unclear["part"]) == (seq, part):
                sent = await self._find(message, unclear["after"])
            if not sent:
                place.sending = {"seq": seq, "part": part, "after": self.newest}
                self._record.save()
                key = f"{self._link.id}-{seq}-{part}"
                sent = await self._app.send(place.target, message, key)
            self.newest, place.sending = sent, None
            place.has_said(sent, message.text)
            if message.draft:
                self._begin_next(entry, written)
                self._over = False
            place.parts += 1
            if place.parts >= len(messages):
                break
            self._record.save()
        if not self._writing.id:
            self._begin_next(entry, written)
        self._done(entry)

    async def _stickers(self, entry: dict[str, Any]) -> tuple[str, list[str]]:
        """The text and the pictures of its stickers.

        An app without files gets the words of the user's, and nothing of a Gems'.
        """
        text = entry["text"]
        if not (keys := entry.get("stickers")):
            return text, []
        known = (await asyncio.to_thread(shelf)).stickers
        stickers = [known[key] for key in keys if key in known]
        if FILES not in self._app.can:
            words = [one.token(self._link.language) for one in stickers]
            return "\n".join([text, *words] if entry["user"] else [text]).strip(), []
        folder = self._record.path.parent / "stickers"
        made = [
            await asyncio.to_thread(file_to_send, sticker, folder)
            for sticker in stickers
        ]
        return text, [str(path) for path in made]

    async def _react(self, reaction: dict[str, str]) -> None:
        try:
            await self._app.react(
                self.place.target, reaction["message"], reaction["emoji"]
            )
        except (ChatRefused, MessageRefused) as exc:
            logger.warning("A chat app refuses a reaction", error=exc.message)

    async def _pass_over(self, entry: dict[str, Any]) -> None:
        """Leave this entry out and say so in the place."""
        lang = language_of(entry["text"], self._link.language)
        if not self._writing.id:
            self._begin_next(entry, self._writing.wanted)
        self._done(entry)
        notice = Outgoing(
            NOT_ACCEPTED[lang], last=self.place.heard, last_at=self.place.heard_at
        )
        try:
            key = f"{self._link.id}-{entry['seq']}-no"
            self.newest = await self._app.send(self.place.target, notice, key)
        except Exception as exc:  # noqa: BLE001 - KT has the message
            logger.debug("Nothing was said about a refused message", error=str(exc))

    async def _find(self, message: Outgoing, after: str) -> str:
        """The id of ``message`` when the place has it already."""
        wanted = _plain(message.text)
        for known in await self._app.history(self.place.target, after):
            if known.own and wanted in _plain(known.text):
                if wanted or len(known.files) == len(message.files):
                    return known.id
        return ""

    def _stuck(self) -> None:
        """What stands first has not been sent, and nothing after it is tried."""
        self.place.sending, self._failed = None, False
        self.place.held_since = self.place.held_since or time.time()
        self._record.save()


def _is_plain(entry: dict[str, Any]) -> bool:
    """Whether an entry is words alone."""
    more = ("react", "files", "stickers", "reply_to")
    return not any(entry.get(one) for one in more)


def _dated(entry: dict[str, Any], before: float) -> str:
    """The text of an entry, with its time when it was written ``before`` that."""
    if entry.get("react") or entry.get("at", before) >= before:
        return entry["text"]
    written = time.strftime("%m-%d %H:%M", time.localtime(entry["at"]))
    return f"[{written}] {entry['text']}".strip()


def _plain(text: str) -> str:
    return " ".join(text.split())


__all__ = ["Delivery"]
