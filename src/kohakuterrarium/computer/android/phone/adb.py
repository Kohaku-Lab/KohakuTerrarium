"""The ADB server of our own phones, and commands for one of them.

The server has a port of its own and looks for no phones: not on USB, not in the
network, and not among other emulators.
"""

import asyncio
import os
import socket
import struct
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.computer.android.phone.programs import Program
from kohakuterrarium.computer.errors import ScreenError, ScreenLostError
from kohakuterrarium.utils.network.local_port import open_local

START_S = 15.0
ANSWER_S = 30.0
BACK_S = 3.0
AWAY = ("not found", "offline")
OUT, ERR, END = 1, 2, 3
# Names no phone on USB has; the server then takes none.
NO_USB_PHONE = "kohakuterrarium-takes-none"
ALONE = {
    "ADB_MDNS_AUTO_CONNECT": "none",
    # below the first port of an emulator, so that it finds none by itself
    "ADB_LOCAL_TRANSPORT_MAX_PORT": "5554",
}


class PhoneAwayError(ScreenLostError):
    """The server does not reach the phone now."""


@dataclass(frozen=True)
class Said:
    """What a command in the phone wrote, and how it ended."""

    code: int | None
    out: bytes

    @property
    def text(self) -> str:
        return self.out.decode("utf-8", "replace").strip()


class AdbServer:
    """Starts the server at its first use; ``port_file`` lets a later run find it."""

    def __init__(
        self,
        program: Callable[[], Path],
        port_file: Path,
        environment: Callable[[], dict[str, str]],
    ) -> None:
        self._program = program
        self._port_file = port_file
        self._environment = environment
        self._port = 0
        self._starting = asyncio.Lock()

    @property
    def port(self) -> int:
        """The port of the running server, 0 before its start."""
        return self._port

    async def start(self) -> int:
        """The port of the server, which runs afterwards."""
        async with self._starting:
            known = self._port or _number_in(self._port_file)
            if known and await self._answers(known):
                self._port = known
                return known
            self._port_file.parent.mkdir(parents=True, exist_ok=True)
            self._port = await self._new(free_port())
            self._port_file.write_text(str(self._port), encoding="utf-8")
            return self._port

    async def rest(self) -> None:
        """End the server when it knows no phone any more."""
        with suppress(ScreenError, OSError, EOFError):
            reader, writer = await self._ask("host:devices")
            phones = (await reader.read())[4:].decode("utf-8", "replace").splitlines()
            writer.close()
            if all(phone.endswith("offline") for phone in phones):
                _, writer = await self._ask("host:kill")
                writer.close()
                self._port = 0

    async def tell_of(self, console: int) -> None:
        """Make the emulator with this console port known, as it does at its start."""
        with suppress(ScreenError):
            _, writer = await self._ask(f"host:emulator:{console + 1}")
            writer.close()

    async def open(
        self, serial: str, service: str
    ) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        """A connection to ``service`` in the phone ``serial``.

        The emulator drops its phone for a moment now and then; that is waited for.
        """
        until = asyncio.get_running_loop().time() + BACK_S
        while True:
            await self.start()
            try:
                return await self._ask(f"host:transport:{serial}", service)
            except PhoneAwayError:
                if asyncio.get_running_loop().time() > until:
                    raise
            await asyncio.sleep(0.1)

    async def _new(self, port: int) -> int:
        environment = {**self._environment(), **ALONE}
        environment["ANDROID_ADB_SERVER_PORT"] = str(port)
        command = [str(self._program()), "--one-device", NO_USB_PHONE]
        log = self._port_file.with_name("adb.log")
        program = await Program.start(
            [*command, "server", "nodaemon"], environment, log
        )
        until = asyncio.get_running_loop().time() + START_S
        while not await self._answers(port):
            if not program.alive:
                raise ScreenError("the ADB server did not start")
            if asyncio.get_running_loop().time() > until:
                await program.kill()
                raise ScreenError("the ADB server gives no answer")
            await asyncio.sleep(0.1)
        return port

    async def _answers(self, port: int) -> bool:
        try:
            reader, writer = await self._ask("host:version", port=port)
        except ScreenError:
            return False
        writer.close()
        return True

    async def _ask(
        self, *requests: str, port: int = 0
    ) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        try:
            reader, writer = await asyncio.wait_for(
                open_local(port or self._port, limit=1 << 24),
                ANSWER_S,
            )
        except (OSError, asyncio.TimeoutError) as exc:
            raise ScreenLostError("the ADB server is gone") from exc
        try:
            for request in requests:
                await asyncio.wait_for(_request(reader, writer, request), ANSWER_S)
        except BaseException as exc:
            writer.close()
            if isinstance(exc, (OSError, EOFError, asyncio.TimeoutError)):
                raise ScreenLostError("the phone gives no answer") from exc
            raise
        return reader, writer


class Phone:
    """One phone known to ``server``."""

    def __init__(self, server: AdbServer, serial: str) -> None:
        self.server = server
        self.serial = serial

    async def output(self, command: str, timeout: float = ANSWER_S) -> bytes:
        """The bytes ``command`` writes, without its errors."""
        return await self.ask(f"exec:{command}", timeout)

    async def ask(self, service: str, timeout: float = ANSWER_S) -> bytes:
        """Everything a service of the phone answers until it ends."""
        reader, writer = await self.server.open(self.serial, service)
        try:
            return await asyncio.wait_for(reader.read(), timeout)
        except asyncio.TimeoutError:
            raise ScreenError(f"the phone took longer than {timeout:g} s") from None
        except ConnectionError as exc:
            raise ScreenLostError("the phone is gone") from exc
        finally:
            writer.close()

    async def shell(
        self, command: str, timeout: float = ANSWER_S, *, partly: bool = False
    ) -> Said:
        """Run ``command`` and return what it wrote with its exit code.

        With ``partly`` a command without an end in time gives what it wrote so far,
        and no exit code.
        """
        reader, writer = await self.server.open(self.serial, f"shell,v2,raw:{command}")
        out = bytearray()
        try:
            code = await asyncio.wait_for(_packets(reader, out), timeout)
            return Said(code, bytes(out))
        except asyncio.TimeoutError:
            if partly:
                return Said(None, bytes(out))
            raise ScreenError(f"the phone took longer than {timeout:g} s") from None
        except (ConnectionError, EOFError) as exc:
            raise ScreenLostError("the phone is gone") from exc
        finally:
            writer.close()

    async def send_file(self, source: Path, target: str) -> None:
        """Put a file of this computer into the phone."""
        data = await asyncio.to_thread(source.read_bytes)
        reader, writer = await self.server.open(self.serial, "sync:")
        try:
            head = f"{target},{0o100644}".encode()
            writer.write(b"SEND" + struct.pack("<I", len(head)) + head)
            for start in range(0, len(data), 1 << 16):
                part = data[start : start + (1 << 16)]
                writer.write(b"DATA" + struct.pack("<I", len(part)) + part)
                await writer.drain()
            writer.write(b"DONE" + struct.pack("<I", 0))
            answer = await asyncio.wait_for(reader.readexactly(8), ANSWER_S)
        except (OSError, EOFError, asyncio.TimeoutError) as exc:
            raise ScreenLostError("the phone is gone") from exc
        finally:
            writer.close()
        if answer[:4] != b"OKAY":
            raise ScreenError(f"the phone did not take the file {target}")


def free_port() -> int:
    """A port nobody uses now; Windows keeps whole ranges for itself."""
    with _bound(0) as server:
        return server.getsockname()[1]


def usable(port: int) -> bool:
    try:
        _bound(port).close()
    except OSError:
        return False
    return True


def is_heard(port: int) -> bool:
    """Whether a program listens there.

    On Linux and macOS a port without one is not usable for a minute after a talk.
    """
    if os.name == "nt":
        return not usable(port)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as asking:
        return asking.connect_ex(("127.0.0.1", port)) == 0


def _bound(port: int) -> socket.socket:
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name == "nt":
        server.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        server.bind(("127.0.0.1", port))
    except OSError:
        server.close()
        raise
    return server


async def _request(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter, request: str
) -> None:
    data = request.encode("utf-8")
    writer.write(f"{len(data):04x}".encode() + data)
    if await reader.readexactly(4) != b"OKAY":
        size = int(await reader.readexactly(4), 16)
        said = (await reader.readexactly(size)).decode("utf-8", "replace")
        away = any(word in said for word in AWAY)
        raise (PhoneAwayError if away else ScreenLostError)(f"ADB: {said}")


async def _packets(reader: asyncio.StreamReader, out: bytearray) -> int:
    while True:
        kind, size = struct.unpack("<BI", await reader.readexactly(5))
        data = await reader.readexactly(size)
        if kind in (OUT, ERR):
            out += data
        elif kind == END:
            return data[0]


def _number_in(path: Path) -> int:
    try:
        return int(path.read_text("utf-8"))
    except (OSError, ValueError):
        return 0
