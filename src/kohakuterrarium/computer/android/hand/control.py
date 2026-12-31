"""One open connection to the control server that runs in a phone."""

import asyncio
from contextlib import suppress

from kohakuterrarium.computer.android.hand import messages
from kohakuterrarium.computer.android.hand.server import started
from kohakuterrarium.computer.android.phone.adb import Phone
from kohakuterrarium.computer.errors import ScreenError, ScreenLostError

OPTIONS = "video=false audio=false control=true clipboard_autosync=false"
ANSWER_S = 5.0


class Control:
    """Sends messages in order; pasted text is answered."""

    def __init__(
        self,
        program: asyncio.StreamWriter,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        self._program = program
        self._reader = reader
        self._writer = writer
        self._pastes = 0
        # how many messages were given to the connection, whether they arrived or not
        self.given = 0
        self._answers: dict[int, asyncio.Future] = {}
        self._reading = asyncio.create_task(self._read())

    @classmethod
    async def start(cls, phone: Phone) -> "Control":
        """Start the server and connect to it."""
        return cls(*await started(phone, OPTIONS))

    @property
    def alive(self) -> bool:
        return not self._reading.done()

    async def ended(self) -> None:
        """Wait until the connection is gone, for whatever reason."""
        await asyncio.wait({self._reading})

    async def send(self, message: bytes) -> None:
        if not self.alive:
            raise ScreenLostError("the connection to the phone ended")
        self.given += 1
        try:
            self._writer.write(message)
            await self._writer.drain()
        except (ConnectionError, RuntimeError) as exc:
            raise ScreenLostError("the connection to the phone ended") from exc

    async def paste(self, text: str) -> None:
        """Write any text into the field that has the focus."""
        self._pastes += 1
        number = self._pastes
        answer = self._answers[number] = asyncio.get_running_loop().create_future()
        try:
            await self.send(messages.paste(number, text))
            await asyncio.wait_for(answer, ANSWER_S)
        except asyncio.TimeoutError:
            raise ScreenError("the phone did not take the text") from None
        finally:
            del self._answers[number]

    async def close(self) -> None:
        self._writer.close()
        self._program.close()
        await asyncio.wait({self._reading}, timeout=ANSWER_S)

    async def _read(self) -> None:
        with suppress(OSError, EOFError):
            while True:
                answer = await self._reader.readexactly(messages.ANSWER_BYTES)
                waiting = self._answers.get(int.from_bytes(answer[1:], "big"))
                if waiting is not None and not waiting.done():
                    waiting.set_result(None)
        for waiting in self._answers.values():
            if not waiting.done():
                waiting.set_exception(ScreenLostError("the phone is gone"))
