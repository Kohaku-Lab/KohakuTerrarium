"""The picture stream of the emulator, answered with bytes that a real one sent."""

import asyncio
import hashlib
import io
import struct
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from kohakuterrarium.computer.android.live import door as door_module
from kohakuterrarium.computer.android.live import view as view_module
from kohakuterrarium.computer.android.live.call import Call, CallError
from kohakuterrarium.computer.android.live.door import Door, find_door
from kohakuterrarium.computer.android.live.effect import PhoneEffect
from kohakuterrarium.computer.android.live.messages import shot, wanted
from kohakuterrarium.computer.android.live.view import PhoneView
from kohakuterrarium.computer.places.protocol import Desk

FIXTURES = Path(__file__).parents[4] / "fixtures" / "computer"
PICTURE = (FIXTURES / "emulator_picture.bin").read_bytes()
REFUSED = (FIXTURES / "emulator_refused.bin").read_bytes()
# what Google's own gRPC client read of the same screen
PIXELS = "363d8282f3bc99999a611503e3f2d796fa8e926fc8de450d6ccce1a4008f3def"
SIZE = (18, 40)
GREETING_BYTES, DATA, ROOM, SETTINGS = 24, 0, 8, 4


class Emulator:
    """Sends ``answer`` to each call, and adds up the room it is given for more."""

    def __init__(self, answer: bytes) -> None:
        self.answer = answer
        self.room = 0
        self.calls: list[asyncio.StreamWriter] = []

    async def start(self) -> Door:
        self._server = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        return Door(self._server.sockets[0].getsockname()[1], "word")

    async def _serve(self, reader, writer) -> None:
        self.calls.append(writer)
        await reader.readexactly(GREETING_BYTES)
        writer.write(self.answer)
        self.room = -_data_bytes(self.answer)
        try:
            while True:
                head = await reader.readexactly(9)
                body = await reader.readexactly(int.from_bytes(head[:3], "big"))
                stream = int.from_bytes(head[5:], "big")
                if head[3] == SETTINGS and body:
                    self.room += dict(struct.iter_unpack(">HI", body))[4]
                elif head[3] == ROOM and stream:
                    self.room += int.from_bytes(body, "big")
        except (asyncio.IncompleteReadError, ConnectionError):
            writer.close()

    def end(self) -> None:
        self._server.close()
        for call in self.calls:
            call.close()


def _frames(raw: bytes) -> list[bytes]:
    frames = []
    while raw:
        size = 9 + int.from_bytes(raw[:3], "big")
        frames.append(raw[:size])
        raw = raw[size:]
    return frames


def _opening() -> bytes:
    """What the emulator answers before the first picture."""
    return b"".join(frame for frame in _frames(PICTURE) if frame[3] != DATA)


def _data_bytes(raw: bytes) -> int:
    return sum(len(frame) - 9 for frame in _frames(raw) if frame[3] == DATA)


def frame_of(image: Image.Image) -> bytes:
    """A picture as the emulator would send it on the open stream."""

    def part(field: int, data: bytes) -> bytes:
        length = bytes((len(data) & 0x7F | 0x80, len(data) >> 7))
        return bytes((field << 3 | 2,)) + length + data

    size = bytes((3 << 3, image.width, 4 << 3, image.height))
    message = part(1, size) + part(4, image.tobytes())
    body = struct.pack(">BI", 0, len(message)) + message
    return len(body).to_bytes(3, "big") + bytes((DATA, 0, 0, 0, 0, 1)) + body


@pytest.fixture
async def emulator():
    emulator = Emulator(PICTURE)
    yield emulator
    emulator.end()


@pytest.fixture
async def view(emulator, monkeypatch):
    door = await emulator.start()
    monkeypatch.setattr(view_module, "find_door", lambda *_: door)
    phone = SimpleNamespace(rotation=0)

    async def shell(command, timeout):
        return SimpleNamespace(text=f"mRotation=ROTATION_{phone.rotation}")

    phone.shell = shell
    view = PhoneView(SimpleNamespace(phone=phone, console=1, folder=Path()))
    view.phone = phone
    yield view
    await view.close()


async def look(view, *, fresh=False, fit=SIZE, wait=2.0) -> Image.Image | None:
    jpeg = await view.next(fresh=fresh, fit=fit, quality=95, wait=wait)
    return Image.open(io.BytesIO(jpeg)).convert("RGB") if jpeg else None


async def test_a_real_answer_is_read_as_googles_own_client_reads_it(emulator):
    call = await Call.start(*await emulator.start(), "/path", wanted(SIZE), 1 << 20)
    taken = shot(await call.next())
    await call.close()
    assert taken.whole and (taken.width, taken.height) == SIZE
    assert hashlib.sha256(taken.pixels).hexdigest() == PIXELS


async def test_a_refused_call_is_an_error(emulator):
    emulator.answer = REFUSED
    call = await Call.start(*await emulator.start(), "/path", wanted(SIZE), 1 << 20)
    with pytest.raises(CallError):
        await call.next()
    await call.close()


async def test_a_still_screen_gives_one_picture_and_leaves_room_for_no_other(
    view, emulator
):
    assert (await look(view)).size == SIZE
    await asyncio.sleep(0)
    assert emulator.room < SIZE[0] * SIZE[1] * 3
    assert await look(view, wait=0.05) is None
    assert (await look(view, fresh=True)).size == SIZE


async def test_after_a_pause_a_fresh_picture_is_the_newest(view, emulator):
    await look(view)
    for colour in ("red", "blue"):
        emulator.calls[0].write(frame_of(Image.new("RGB", SIZE, colour)))
    red, _, blue = (await look(view, fresh=True)).getpixel((5, 5))
    assert blue > 200 and red < 50


async def test_a_letter_in_the_stream_is_an_effect_and_a_caret_is_none(view, emulator):
    async def whole():
        raise AssertionError("the stream has the pictures")

    seen = PhoneEffect(view, whole)
    now = Image.new("RGB", SIZE, "white")
    emulator.answer = _opening() + frame_of(now)
    before = await seen.look((SIZE[0] * 2, SIZE[1] * 2))
    step = {"do": "type", "text": "a"}
    now.paste("black", (4, 4, 5, 20))
    emulator.calls[0].write(frame_of(now))
    assert not await seen.shows(step, before, 0.05)
    now.paste("black", (4, 4, 12, 20))
    emulator.calls[0].write(frame_of(now))
    assert await seen.shows(step, before, 2.0)


@pytest.mark.parametrize("turned, red_at", [(90, (2, 9)), (270, (37, 9))])
async def test_a_turned_phone_stands_upright(view, emulator, turned, red_at):
    lying = Image.new("RGB", SIZE, "white")
    lying.paste("red", (0, 0, 18, 10))
    emulator.answer = _opening() + frame_of(lying)
    view.phone.rotation = turned
    image = await look(view, fit=(40, 40))
    assert image.size == (40, 18) and view.turned == turned
    assert image.getpixel(red_at)[1] < 60 < image.getpixel((20, 9))[1]


async def test_when_the_stream_breaks_the_pictures_come_one_by_one(
    place, android, emulator, monkeypatch
):
    door = await emulator.start()
    monkeypatch.setattr(view_module, "find_door", lambda *_: door)
    await place.set_up(lambda stage: None)
    screen = await place.open(Desk("s1", "alice"))
    try:
        streamed = Image.open(io.BytesIO(await screen.view(wait=2)))
        assert streamed.size == SIZE
        emulator.end()
        one = Image.open(io.BytesIO(await screen.view(wait=2)))
        assert one.size == android.phone.image.size == screen.size
    finally:
        await screen.close()


@pytest.mark.parametrize(
    "system, variable, inside",
    [
        ("win32", "LOCALAPPDATA", "Temp/avd/running"),
        ("darwin", "HOME", "Library/Caches/TemporaryItems/avd/running"),
        ("linux", "XDG_RUNTIME_DIR", "avd/running"),
    ],
)
def test_the_door_of_the_right_phone_is_found(
    tmp_path, monkeypatch, system, variable, inside
):
    monkeypatch.setattr(door_module.sys, "platform", system)
    folder = tmp_path / inside
    folder.mkdir(parents=True)
    ours, others = tmp_path / "ours", tmp_path / "others"
    for number, phones, console in (
        (1, others, 5586),
        (2, ours, 5588),
        (3, ours, 5586),
    ):
        phones.mkdir(exist_ok=True)
        lines = f"port.serial={console}\navd.dir={phones / 'a.avd'}\n"
        lines += f"grpc.port={number}\ngrpc.token=word{number}=\n"
        (folder / f"pid_{number}.ini").write_text(lines, "utf-8")
    environment = {"HOME": str(tmp_path / "home"), variable: str(tmp_path)}
    assert find_door(5586, ours, environment) == Door(3, "word3=")
    assert find_door(5590, ours, environment) is None
