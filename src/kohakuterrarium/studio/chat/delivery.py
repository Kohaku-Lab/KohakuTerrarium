"""Send one place its share of the outbox, in order, every message once."""

import asyncio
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
from kohakuterrarium.studio.chat.texts import NOT_ACCEPTED, language_of
from kohakuterrarium.utils.file.entry_log import EntryLog
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

FIRST_WAIT_S = 3.0
LONGEST_WAIT_S = 300.0
REFUSED_WAIT_S = 600.0


class Delivery:
    """The sending side of one place.

    A message whose fate is unknown, after a crash or a lost answer, is looked for in
    the place before it is sent again.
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
        self.problem: ChatProblem | None = None
        # The newest message known in the place.
        self.newest = place.seen
        self._app = app
        self._link = link
        self._outbox = outbox
        self._record = record
        self._look = asyncio.Event()
        self._task = asyncio.create_task(self._run(), name=f"chat_send_{place.key}")

    def look(self) -> None:
        """There may be something to send, or the place may take messages again."""
        self._look.set()

    async def stop(self) -> None:
        self._task.cancel()
        await asyncio.gather(self._task, return_exceptions=True)

    async def _run(self) -> None:
        wait = FIRST_WAIT_S
        while True:
            self._look.clear()
            entry = self._next()
            if entry is None:
                await self._look.wait()
                continue
            again: float | None = None
            try:
                await self._send(entry)
                self.problem, wait = None, FIRST_WAIT_S
                continue
            except NotNow as exc:
                self._not_sent()
                again = exc.again_in
            except MessageRefused as exc:
                logger.warning("A chat app refuses one message", error=exc.message)
                await self._pass_over(entry)
                continue
            except ChatRefused as exc:
                self._not_sent()
                self.problem, again = exc.problem, REFUSED_WAIT_S
                logger.warning("A chat app refuses a message", error=exc.message)
            except Exception as exc:  # noqa: BLE001 - it is sent later
                logger.warning("A chat message was not sent", error=str(exc))
                again, wait = wait, min(wait * 2, LONGEST_WAIT_S)
                await asyncio.sleep(again)
                continue
            try:
                await asyncio.wait_for(self._look.wait(), again)
            except asyncio.TimeoutError:
                continue

    def _next(self) -> dict[str, Any] | None:
        """The next entry for this place; others are passed over."""
        for entry in self._outbox.after(self.place.sent):
            for_user_only = entry["user"] and not self._app.shows_user
            if self.place.key in entry["places"] and not for_user_only:
                return entry
            self.place.sent, self.place.parts = entry["seq"], 0
        return None

    async def _send(self, entry: dict[str, Any]) -> None:
        place, seq = self.place, entry["seq"]
        if reaction := entry.get("react"):
            await self._react(reaction)
            place.sent, place.parts = seq, 0
            self._record.save()
            return
        text, pictures = await self._stickers(entry)
        messages = outgoing(
            self._app,
            text,
            speaker=self._link.owner_name or "You" if entry["user"] else "",
            files=[*(entry.get("files") or ()), *pictures],
            quiet=entry.get("quiet", False),
            reply_to=entry.get("reply_to", ""),
            whole=self._record.path.parent / "long" / f"message-{seq}.md",
        )
        while place.parts < len(messages):
            message, part = messages[place.parts], place.parts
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
            place.parts += 1
            if place.parts >= len(messages):
                break
            self._record.save()
        place.sent, place.parts = seq, 0
        self._record.save()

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
        self.place.sending = None
        self.place.sent, self.place.parts = entry["seq"], 0
        self._record.save()
        try:
            key = f"{self._link.id}-{entry['seq']}-no"
            self.newest = await self._app.send(
                self.place.target, Outgoing(NOT_ACCEPTED[lang]), key
            )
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

    def _not_sent(self) -> None:
        self.place.sending = None
        self._record.save()


def _plain(text: str) -> str:
    return " ".join(text.split())


__all__ = ["Delivery"]
