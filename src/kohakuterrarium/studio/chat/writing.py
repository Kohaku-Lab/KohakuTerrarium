"""An answer that a place shows while it is still being written."""

from kohakuterrarium.modules.chat_app.base import ChatApp, Outgoing
from kohakuterrarium.studio.chat.record import Place
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.page_links import links_as_words

logger = get_logger(__name__)

# An answer shorter than this appears as a whole.
FIRST_CHARS = 16
# So much of a message stays free, a quarter at most, to end it at a good place when the
# answer is longer.
ROOM_CHARS = 300


class Writing:
    """What a place shows of one answer; it only grows."""

    def __init__(self, app: ChatApp, place: Place) -> None:
        # The app's name for it; empty as long as nothing is shown.
        self.id = ""
        self.text = ""
        # What is written of it.
        self.wanted = ""
        self._app = app
        self._place = place
        self._gave_up = False

    def grows(self, text: str) -> None:
        """The answer is written so far."""
        self.wanted = links_as_words(text).rstrip()

    def over(self) -> None:
        """Nothing more is written of it; what comes now is of the next answer."""
        self.wanted = ""

    def following(self) -> "Writing":
        """The answer after this one, with what is written of it already."""
        after = Writing(self._app, self._place)
        after.wanted = self.wanted
        return after

    async def show(self) -> None:
        """Bring the place up to what is written; it is only a nicety."""
        text = self.wanted
        if self._gave_up or text == self.text or not text.startswith(self.text):
            return
        limit = self._app.text_limit
        if not FIRST_CHARS <= len(text) <= limit - min(ROOM_CHARS, limit // 4):
            return
        place, self.text = self._place, text
        message = Outgoing(
            text, quiet=True, last=place.heard, last_at=place.heard_at, interim=True
        )
        try:
            self.id = await self._app.write(place.target, message, self.id)
            self._gave_up = not self.id
        except Exception as exc:  # noqa: BLE001 - the whole answer is sent in any case
            logger.debug("An answer is not shown on", error=str(exc))
            self._gave_up = True
        if not self.id:
            self.text = ""


__all__ = ["Writing"]
