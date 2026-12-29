"""What somebody hears live: the newest, for as long as they ask for it."""

import queue
import threading

import pytest

from kohakuterrarium.computer.places.known import known_places
from kohakuterrarium.computer.sound import live as module
from kohakuterrarium.computer.sound.live import KEPT_BYTES, Listeners
from kohakuterrarium.computer.sound.takes import SoundError

PIECE = b"\1\0\2\0" * 2400


class Source:
    """Gives what is put in, and ends with an empty piece."""

    def __init__(self) -> None:
        self.pieces: queue.Queue[bytes] = queue.Queue()
        self.taken, self.closed = threading.Semaphore(0), threading.Event()

    def read(self) -> bytes:
        self.taken.release()
        return self.pieces.get(timeout=30)

    def close(self) -> None:
        self.closed.set()


@pytest.fixture
def sources():
    return []


@pytest.fixture
def listeners(sources):
    def open_source():
        sources.append(Source())
        sources[-1].pieces.put(PIECE)
        return sources[-1]

    listeners = Listeners(open_source)
    yield listeners
    for source in sources:
        source.pieces.put(b"")
    listeners.close()


def _hear(listeners, who: str) -> bytes:
    said = {}
    done = threading.Event()

    def write(answer) -> None:
        said.update(answer)
        done.set()

    listeners.serve({"id": 7, "who": who}, write)
    assert done.wait(30) and said["id"] == 7
    if "error" in said:
        raise SoundError(said["error"])
    return module.base64.b64decode(said["data"])


def test_who_comes_late_hears_the_newest_and_not_all_that_was(listeners, sources):
    assert _hear(listeners, "page") == PIECE
    (source,) = sources
    many = 2 * KEPT_BYTES // len(PIECE)
    for number in range(many):
        source.pieces.put(bytes([number]) * len(PIECE))
    # one more is asked for once the last one has been kept
    for _ in range(many + 2):
        assert source.taken.acquire(timeout=30)
    sound = _hear(listeners, "page")
    assert len(sound) == KEPT_BYTES and sound.endswith(bytes([many - 1]) * len(PIECE))


def test_two_hear_the_same_and_the_end_of_one_is_not_that_of_the_other(
    listeners, sources
):
    assert _hear(listeners, "page") == _hear(listeners, "phone") == PIECE
    page, phone = sources
    page.pieces.put(PIECE)
    listeners.answer({"who": "page", "end": True})
    assert page.closed.wait(30) and not phone.closed.is_set()
    phone.pieces.put(PIECE)
    assert _hear(listeners, "phone") == PIECE


def test_a_listener_that_went_away_without_a_word_is_let_go(
    listeners, sources, monkeypatch
):
    _hear(listeners, "page")
    monkeypatch.setattr(module, "GONE_S", 0.0)
    sources[0].pieces.put(PIECE)
    assert sources[0].closed.wait(30)


def test_why_there_is_no_sound_is_said_and_the_next_try_begins_anew(sources):
    whys = iter([OSError("no sound server"), None])

    def open_source():
        if why := next(whys):
            raise why
        sources.append(Source())
        sources[-1].pieces.put(PIECE)
        return sources[-1]

    listeners = Listeners(open_source)
    with pytest.raises(SoundError, match="no sound server"):
        _hear(listeners, "page")
    assert _hear(listeners, "page") == PIECE
    sources[0].pieces.put(b"")
    listeners.close()


def test_a_place_that_cannot_be_heard_says_why_and_offers_no_listening():
    for place in known_places().values():
        features = place.features
        assert ("listen" in features.steps) == (not features.deaf), place.id
