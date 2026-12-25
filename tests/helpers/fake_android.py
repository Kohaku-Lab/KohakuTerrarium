"""Android phones made of plain values, for tests without Google's programs.

``FakeAndroid`` stands in for the two programs KohakuTerrarium starts: the ADB server
and the emulator. Both are real servers on this computer, so everything that talks
to them is the code under test. A phone is an image, an activity, files and the
list of what its control server was told; ``asleep`` keeps those of ended ones.
"""

import asyncio
import os
import re
import struct
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw

from kohakuterrarium.computer.android import place as place_module
from kohakuterrarium.computer.android.hand import program
from kohakuterrarium.computer.android.phone import adb, running
from kohakuterrarium.computer.android.place import AndroidPlace
from kohakuterrarium.computer.android.sdk.packages import Host
from kohakuterrarium.computer.android.sdk.sdk import Sdk

HOST = Host("windows", "x64")
ENDING = ".exe" if sys.platform == "win32" else ""
SIZE = (72, 160)
HOME_ACTIVITY = "launcher/.Main"
EMULATOR, ADB = "emulator/emulator", "platform-tools/adb"
WORDS = '<node text="{}" bounds="[{},{}][{},{}]"/>'


@dataclass
class FakePhone:
    name: str
    image: Image.Image = field(default_factory=lambda: Image.new("RGB", SIZE, "white"))
    activity: str = HOME_ACTIVITY
    front: str = ""
    words: list[tuple[str, tuple[int, int, int, int]]] = field(default_factory=list)
    moving: bool = False
    files: dict[str, bytes] = field(default_factory=dict)
    told: list[tuple] = field(default_factory=list)
    said: list[str] = field(default_factory=list)
    user: str = "shell"
    walled: bool = False
    # answers of ``run`` steps: a part of the script, and code and text
    scripts: dict[str, tuple[int, str]] = field(default_factory=dict)
    # ends the control connections that are open now
    ended: asyncio.Event = field(default_factory=asyncio.Event)
    # how many requests the ADB server does not reach the phone for
    away: int = 0
    # how many answers break off in the middle
    broken: int = 0
    # whether the control server falls silent instead of taking a paste
    mute: bool = False
    # how many times it is asked before its storage is there
    mounting: int = 0
    # whether its screen is on
    lit: bool = True
    # draws what a message changes in the app
    draws: Callable[[], None] | None = None
    # what a server that listens sends, and the names of those that run
    sound: bytes = b"\0\0\0\0"
    listeners: set[str] = field(default_factory=set)

    def drop(self, away: int = 0) -> None:
        """End every control connection, as the emulator does now and then."""
        self.away = away
        self.ended.set()
        self.ended = asyncio.Event()

    def answer(self) -> None:
        """Let the app draw what a key or text does in it."""
        if self.draws is not None:
            self.draws()

    def paint(self, box: tuple[int, int, int, int], colour: str) -> None:
        ImageDraw.Draw(self.image).rectangle(box, fill=colour)

    def shell(self, command: str) -> tuple[int, str]:
        """What the shell of the phone does with the commands KohakuTerrarium gives."""
        self.said.append(command)
        if command == "[ -d /sdcard/ ] && getprop sys.boot_completed":
            if self.mounting:
                self.mounting -= 1
                return 1, ""
            return 0, "1\n"
        if "keyevent SLEEP" in command or "keyevent WAKEUP" in command:
            self.lit = "WAKEUP" in command
            return 0, ""
        if command == "id -un":
            return 0, f"{self.user}\n"
        if command == "[ ! -s /system/xbin/su ]":
            return (0 if self.walled else 1), ""
        if "iptables" in command:
            if self.user != "root":
                return 4, "Permission denied (you must be root)"
            self.walled = "-I OUTPUT" in command
            return 0, ""
        if found := re.fullmatch(r"\[ -[es] '?(.*?)'? \]", command):
            return (0 if found[1] in self.files else 1), ""
        if "timeout -s KILL" in command:
            for part, answer in self.scripts.items():
                if part in command:
                    return answer
        return 0, ""

    def screencap(self) -> bytes:
        head = struct.pack("<4I", *self.image.size, 1, 0)
        return head + self.image.convert("RGBA").tobytes()

    def output(self, command: str) -> bytes:
        if command == "screencap":
            return self.screencap()
        if command.startswith("dumpsys window displays"):
            app, _, name = self.activity.partition("/")
            front = self.front or f"{app}/{app}{name}"
            return (
                f"  mCurrentFocus=Window{{1b u0 {front}}}\n"
                f"  mFocusedApp=ActivityRecord{{2c u0 {self.activity} t6}}\n"
            ).encode()
        if found := re.fullmatch(r"\[ -e '?(.*?)'? \] && echo there", command):
            return b"there\n" if found[1] in self.files else b""
        if command.startswith("dumpsys input_method"):
            field = "Remote{1f}" if self.field else "null"
            return f"  mServedInputConnection={field}\n".encode()
        if command.startswith("uiautomator"):
            if self.moving:
                return b"ERROR: could not get idle state.\n"
            nodes = "".join(WORDS.format(text, *box) for text, box in self.words)
            xml = f"<?xml version='1.0'?><hierarchy>{nodes}</hierarchy>"
            return f"{xml}UI hierchary dumped to: /dev/tty\n".encode()
        return b""


class FakeProgram:
    """In place of a process: it lives until it is ended."""

    def __init__(self, server: asyncio.Server | None) -> None:
        self.server = server
        self.alive = server is not None

    async def ended(self, seconds: float) -> bool:
        return not self.alive

    async def kill(self) -> None:
        self.end()

    def end(self) -> None:
        self.alive = False
        if self.server is not None:
            self.server.close()


class FakeAndroid:
    """Starts the servers the real programs would be."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        # phones by their serial
        self.phones: dict[str, FakePhone] = {}
        self.asleep: dict[str, FakePhone] = {}
        self.programs: dict[str, FakeProgram] = {}
        self.started: list[tuple[list[str], dict[str, str]]] = []
        # ways to draw this computer cannot do
        self.cannot_draw: set[str] = set()
        self._adb: FakeProgram | None = None

    async def start(
        self, argv: Sequence[str], env: Mapping[str, str], log: Path | None = None
    ) -> FakeProgram:
        self.started.append((list(argv), dict(env)))
        if "nodaemon" in argv:
            port = int(env["ANDROID_ADB_SERVER_PORT"])
            server = await asyncio.start_server(self._serve_adb, "127.0.0.1", port)
            self._adb = FakeProgram(server)
            return self._adb
        name = argv[argv.index("-avd") + 1]
        if argv[argv.index("-gpu") + 1] in self.cannot_draw:
            log.write_text("INFO | hello\nERROR | no graphics card\n", "utf-8")
            return FakeProgram(None)
        console = int(argv[argv.index("-ports") + 1].partition(",")[0])
        return await self._start_phone(name, console)

    async def _start_phone(self, name: str, console: int) -> FakeProgram:
        async def serve(reader, writer):
            await self._serve_console(name, reader, writer)

        server = await asyncio.start_server(serve, "127.0.0.1", console)
        serial = f"emulator-{console}"
        self.phones[serial] = self.asleep.pop(name, None) or FakePhone(name)
        self.programs[serial] = FakeProgram(server)
        return self.programs[serial]

    @property
    def phone(self) -> FakePhone:
        """The only phone that runs."""
        (phone,) = self.phones.values()
        return phone

    @property
    def adb_runs(self) -> bool:
        return self._adb is not None and self._adb.alive

    def lose(self, name: str, *, keep: bool = True) -> None:
        """End a phone, as its emulator does on ``kill``, or as a crash does."""
        for serial, phone in list(self.phones.items()):
            if phone.name == name:
                del self.phones[serial]
                self.programs.pop(serial).end()
                phone.drop()
                if keep:
                    self.asleep[name] = phone

    def end(self) -> None:
        for phone in list(self.phones.values()):
            self.lose(phone.name)
        if self._adb is not None:
            self._adb.end()

    async def _serve_console(self, name, reader, writer) -> None:
        writer.write(b"Android Console: Authentication required\r\nOK\r\n")
        try:
            while line := (await reader.readline()).decode().strip():
                match line.split():
                    case ["auth", "secret"]:
                        writer.write(b"Android Console: type 'help'\r\nOK\r\n")
                    case ["avd", "path"]:
                        path = self.folder / f"{name}.avd"
                        writer.write(f"{path}\r\nOK\r\n".encode())
                    case ["quit"]:
                        break
                    case ["kill"]:
                        writer.write(b"OK: killing emulator, bye bye\r\n")
                        self.lose(name)
                        break
                    case _:
                        writer.write(b"KO: unknown command\r\n")
        finally:
            writer.close()

    async def _serve_adb(self, reader, writer) -> None:
        phone = None
        try:
            while True:
                size = int(await reader.readexactly(4), 16)
                request = (await reader.readexactly(size)).decode()
                if request.startswith("host:transport:"):
                    phone = self.phones.get(request.rpartition(":")[2])
                    if phone is None:
                        writer.write(b"FAIL" + _counted(b"device not found"))
                        return
                    if phone.away:
                        phone.away -= 1
                        writer.write(b"FAIL" + _counted(b"device offline"))
                        return
                    writer.write(b"OKAY")
                elif request.startswith("host:"):
                    self._answer_host(request, writer)
                    return
                else:
                    await self._serve_phone(phone, request, reader, writer)
                    return
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()

    def _answer_host(self, request: str, writer) -> None:
        writer.write(b"OKAY")
        if request == "host:devices":
            listed = "".join(f"{serial}\tdevice\n" for serial in self.phones)
            writer.write(_counted(listed.encode()))
        elif request == "host:kill":
            self._adb.end()

    async def _serve_phone(self, phone: FakePhone, request: str, reader, writer):
        kind, _, rest = request.partition(":")
        if kind == "localabstract" and rest in phone.listeners:
            writer.write(b"OKAY\0" + phone.sound)
            await phone.ended.wait()
            return
        if kind == "localabstract":
            if "scrcpy-program" not in "".join(phone.said):
                writer.write(b"FAIL" + _counted(b"closed"))
                return
            writer.write(b"OKAY\0")
            await self._control(phone, reader, writer)
            return
        writer.write(b"OKAY")
        if kind in ("root", "unroot"):
            phone.user = "root" if kind == "root" else "shell"
        elif kind == "sync":
            await _take_file(phone, reader, writer)
        elif kind == "exec" and "app_process" in rest:
            phone.said.append("scrcpy-program")
            if " audio=true" in rest:
                scid = rest.partition("scid=")[2].split()[0]
                phone.listeners.add(f"scrcpy_{scid}")
            await reader.read()
        elif kind == "exec":
            data = phone.output(rest)
            if phone.broken:
                phone.broken -= 1
                data = data[: len(data) // 2]
            writer.write(data)
        elif kind == "shell,v2,raw":
            code, text = phone.shell(rest)
            data = text.encode()
            writer.write(struct.pack("<BI", 1, len(data)) + data)
            if code < 0:
                await reader.read()
            writer.write(struct.pack("<BI", 3, 1) + bytes([max(0, code)]))
        await writer.drain()

    async def _control(self, phone: FakePhone, reader, writer) -> None:
        """Take down what the control server is told, as names and numbers."""
        stopped = asyncio.create_task(phone.ended.wait())
        reading = asyncio.create_task(_read_messages(phone, reader, writer))
        await asyncio.wait({stopped, reading}, return_when=asyncio.FIRST_COMPLETED)
        stopped.cancel()
        reading.cancel()


async def _read_messages(phone: FakePhone, reader, writer) -> None:
    async def take(form: str) -> tuple:
        return struct.unpack(form, await reader.readexactly(struct.calcsize(form)))

    while kind := await reader.read(1):
        match kind[0]:
            case 0:
                action, code, _, modifiers = await take(">Biii")
                phone.told.append(("key", action, code, modifiers))
                phone.answer()
            case 1:
                (size,) = await take(">I")
                phone.told.append(("text", (await reader.readexactly(size)).decode()))
                phone.answer()
            case 2:
                action, _, x, y, *size = await take(">BqiiHHHII")
                phone.told.append(("touch", action, x, y, tuple(size[:2])))
            case 3:
                x, y, _, _, dx, dy, _ = await take(">iiHHhhI")
                phone.told.append(("scroll", x, y, dx, dy))
            case 9:
                number, paste, size = await take(">qBI")
                text = (await reader.readexactly(size)).decode()
                phone.told.append(("paste", text, bool(paste)))
                if phone.mute:
                    phone.drop()
                    return
                writer.write(struct.pack(">Bq", 1, number))


async def _take_file(phone: FakePhone, reader, writer) -> None:
    data, target = b"", ""
    while True:
        name, size = struct.unpack("<4sI", await reader.readexactly(8))
        if name == b"DONE":
            break
        part = await reader.readexactly(size)
        if name == b"SEND":
            target = part.decode().rpartition(",")[0]
        else:
            data += part
    phone.files[target] = data
    writer.write(b"OKAY" + struct.pack("<I", 0))


def _counted(data: bytes) -> bytes:
    return f"{len(data):04x}".encode() + data


def make_sdk(folder: Path, image_folder: str, ending: str) -> Path:
    """Files where the parts of an SDK are, all empty."""
    for part in (f"{EMULATOR}{ending}", f"{ADB}{ending}", f"{image_folder}/system.img"):
        path = folder / part
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    return folder


def use_fake_android(monkeypatch, tmp_path: Path) -> FakeAndroid:
    """Put the two programs in place; ``~`` holds the word their console asks for."""
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    (home / ".emulator_console_auth_token").write_text("secret\n", "utf-8")
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setitem(os.environ, name, str(home))
    for name in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        monkeypatch.delenv(name, raising=False)
    fake = FakeAndroid(tmp_path / "android" / "phones")
    # each process that runs tests has ports of its own
    first = 20_000 + 200 * int(os.environ.get("PYTEST_XDIST_WORKER", "gw0")[2:])
    monkeypatch.setattr(running, "PORTS", range(first, first + 100, 2))
    monkeypatch.setattr(adb.Program, "start", fake.start)
    monkeypatch.setattr(running, "ASK_EVERY_S", 0.01)
    monkeypatch.setattr(running, "SLEEP_S", 5.0)
    monkeypatch.setattr(place_module, "SETTLE_S", 0.0)

    async def fetch(url, target, checksum, progress=None):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"hand")

    monkeypatch.setattr(program, "fetch_file", fetch)
    return fake


def fake_android_place(tmp_path: Path) -> AndroidPlace:
    """An ``AndroidPlace`` with Google's programs, not set up yet."""
    sdk = make_sdk(tmp_path / "sdk", HOST.image_folder, ENDING)
    return AndroidPlace(tmp_path / "android", Sdk(sdk, HOST), lambda: "")
