"""What a terminal sends to the server of its session: every frame in its order, and what the
user said kept until the server has it.

The socket may take a frame and lose it with the line. A frame the server answers (a message,
an answer to a question, taking a message back, a click in a widget and what a widget shows)
therefore stays until that answer, and goes out again over the next socket under the same id;
the server takes it once.
"""

import asyncio
import time
import uuid
from collections import deque
from collections.abc import AsyncIterator, Collection, Iterator
from contextlib import contextmanager
from typing import Any

from kohakuterrarium.studio.node.attach.input_ops import CONFIRMS_INPUT, KNOWS_CONTENT
from kohakuterrarium.studio.node.attach.widget_frames import CONFIRMS

INPUT, REPLY, CANCEL = "input", "ui_reply", "input_cancel"
CLICK, STATE, BLOCK_STATE = "widget_msg", "widget_state", "inline_ui_state"
# the frames that the server answers with their id: what the user said, and
SAID = (INPUT, REPLY, CANCEL, CLICK)
# how widgets stand, of which the newest counts
STANDS = (STATE, BLOCK_STATE)
# a long frame goes in pieces of so many characters, so many of them on their way at once
PIECE = 64 * 1024
UNDER_WAY = 8


class Letter:
    """One frame; ``text`` is what the user typed for it."""

    def __init__(self, frame: dict, text: str = "", ready: bool = True) -> None:
        kind = str(frame.get("type"))
        about = str(frame.get(CONFIRMS) or frame.get("event_id") or "")
        self.frame, self.text = frame, text
        # the content of a message as it is shown here, when that differs from what is sent
        self.shown: Any = None
        self.key = (kind, about) if kind in SAID + STANDS and about else None
        # the user waits for the answer
        self.is_said = self.key is not None and kind in SAID
        # False while something of it is still on its way to the server
        self.ready = ready
        # over the socket that is open now
        self.sent = False
        self.since = time.monotonic()
        self.answered = asyncio.Event()

    @property
    def is_input(self) -> bool:
        return self.frame.get("type") == INPUT

    def replaces(self, other: "Letter") -> bool:
        """Whether it says how the widget of ``other`` stands by now."""
        same = ("type", "target", "event_id", "ui_turn", "ui_branch", "block")
        return self.frame.get("type") in STANDS and all(
            self.frame.get(one) == other.frame.get(one) for one in same
        )


class Outbox:
    def __init__(self) -> None:
        self._letters: list[Letter] = []
        # what goes to the server by another way and is not there yet: text and since when
        self._beside: dict[object, tuple[str, float]] = {}
        self._news = asyncio.Event()
        # messages the server has and did not show yet
        self._to_be_shown: dict[str, Any] = {}

    def __len__(self) -> int:
        """How many things the user said the server is not known to have."""
        return sum(one.is_said for one in self._letters) + len(self._beside)

    @property
    def oldest(self) -> float | None:
        """Since when the first of them waits."""
        since = [one.since for one in self._letters if one.is_said]
        return min([*since, *(at for _, at in self._beside.values())], default=None)

    @property
    def texts(self) -> list[str]:
        """What the user typed that the server is not known to have, in its order."""
        said = [one.text for one in self._letters]
        return [
            text for text in (*said, *(t for t, _ in self._beside.values())) if text
        ]

    def put(self, frame: dict, text: str = "", ready: bool = True) -> Letter:
        if frame.get("type") == INPUT and frame.get("event_id"):
            frame = {
                **frame,
                CONFIRMS_INPUT: frame["event_id"],
                KNOWS_CONTENT: True,
            }
        elif frame.get("type") in (CLICK, *STANDS):
            frame = {**frame, CONFIRMS: uuid.uuid4().hex}
        letter = Letter(frame, text, ready)
        self._letters = [one for one in self._letters if not letter.replaces(one)]
        self._letters.append(letter)
        self._news.set()
        return letter

    @contextmanager
    def beside(self, text: str) -> Iterator[None]:
        """Count ``text``, which goes by another way, while this lasts."""
        key = object()
        self._beside[key] = (text, time.monotonic())
        try:
            yield
        finally:
            del self._beside[key]

    def release(self, letter: Letter) -> None:
        letter.ready = True
        self._news.set()

    def _next(self) -> Letter | None:
        """The first one that may go: a message waits for the messages before it."""
        held = False
        for letter in self._letters:
            if letter.sent:
                continue
            if letter.ready and not (held and letter.is_input):
                return letter
            held = held or letter.is_input
        return None

    async def next(self) -> Letter:
        while (letter := self._next()) is None:
            await self.wait_for_news()
        return letter

    async def wait_for_news(self) -> None:
        """Until something is put in or may go."""
        self._news.clear()
        await self._news.wait()

    def went(self, letter: Letter) -> None:
        """The socket took it."""
        letter.sent = True
        if letter.key is None:
            self._drop(letter)

    def send_again(self) -> None:
        """A new socket: what the server did not answer over the one before goes again."""
        for letter in self._letters:
            letter.sent = False
        # the history shows those
        self._to_be_shown.clear()
        self._news.set()

    def answer(self, kind: str, event_id: Any) -> Letter | None:
        """The server has the frame of this kind and id."""
        for letter in self._letters:
            if letter.key == (kind, event_id):
                self._drop(letter)
                return letter
        return None

    def known(self, event_ids: Collection[str]) -> None:
        """The server names these messages: it has them."""
        for letter in list(self._letters):
            if letter.is_input and letter.frame.get("event_id") in event_ids:
                self._drop(letter)

    @property
    def messages(self) -> set[str]:
        """The ids of the messages that the server is not known to have."""
        return {str(one.frame.get("event_id")) for one in self._letters if one.is_input}

    def shown(self, event_id: Any) -> Any:
        """The content of a message sent from here that the server shows now."""
        return self._to_be_shown.pop(str(event_id), "")

    def take_back(self, event_id: str) -> bool:
        """Drop a message that never went out; False when it did, or is none of these."""
        for letter in self._letters:
            if letter.key == (INPUT, event_id) and not letter.sent:
                self._drop(letter)
                return True
        return False

    def _drop(self, letter: Letter) -> None:
        if letter in self._letters:
            self._letters.remove(letter)
            if letter.is_input and letter.sent and letter.key is not None:
                shown = letter.shown or letter.frame.get("content")
                self._to_be_shown[letter.key[1]] = shown
        letter.answered.set()


async def in_pieces(ws: Any, text: str, came: Any) -> AsyncIterator[str]:
    """``text`` as pieces of one message, not faster than the server gets them.

    ``came(count)`` is told how many characters arrived.
    """
    under_way: deque[tuple[Any, int]] = deque()
    for start in range(0, len(text), PIECE):
        piece = text[start : start + PIECE]
        yield piece
        under_way.append((await ws.ping(), start + len(piece)))
        if len(under_way) >= UNDER_WAY:
            pong, count = under_way.popleft()
            await pong
            came(count)
