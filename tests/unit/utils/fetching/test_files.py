"""A large file goes on where it broke off, and is never put together wrongly."""

import httpx
import pytest

from kohakuterrarium.utils.fetching import files
from kohakuterrarium.utils.fetching.errors import FetchError

DATA = bytes(range(256)) * 40
URL = "https://x/large.zip"


class Server:
    """Sends ``DATA``, and breaks off after ``breaks`` bytes, once for each of them."""

    def __init__(self) -> None:
        self.breaks: list[int] = []
        self.knows_ranges = True
        self.asked: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        wanted = request.headers.get("Range", "")
        self.asked.append(wanted)
        start = int(wanted[6:-1]) if wanted and self.knows_ranges else 0
        if start >= len(DATA):
            return httpx.Response(
                416, headers={"Content-Range": f"bytes */{len(DATA)}"}
            )
        length = self.breaks.pop(0) if self.breaks else len(DATA)

        async def body():
            yield DATA[start : start + length]
            if start + length < len(DATA):
                raise httpx.ReadError("broke off", request=request)

        return httpx.Response(206 if start else 200, content=body())


@pytest.fixture
def server(monkeypatch):
    server, client = Server(), httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **more: client(**more | {"transport": httpx.MockTransport(server)}),
    )
    return server


@pytest.mark.parametrize(
    "breaks, knows_ranges, asked",
    [
        ([4000, 3000], True, ["", "bytes=4000-", "bytes=7000-"]),
        ([4000], False, ["", "bytes=4000-"]),
    ],
    ids=["goes on", "the server starts again"],
)
async def test_breaks_in_one_go(server, tmp_path, breaks, knows_ranges, asked):
    server.breaks, server.knows_ranges = breaks, knows_ranges
    seen: list[int] = []
    target = tmp_path / "file"
    await files.continue_file(URL, target, progress=seen.append, pauses=(0,))
    assert target.read_bytes() == DATA and seen[-1] == len(DATA)
    assert server.asked == asked


async def test_the_next_call_goes_on_and_a_damaged_file_starts_again(server, tmp_path):
    target = tmp_path / "file"
    server.breaks = [6000]
    with pytest.raises(FetchError, match="broke off"):
        await files.continue_file(URL, target, pauses=())
    assert not target.exists()
    await files.continue_file(URL, target, pauses=())
    assert target.read_bytes() == DATA and server.asked[-1] == "bytes=6000-"

    # what is there already does not belong to the file: it is not kept for ever
    target.with_name("file.part").write_bytes(b"other")
    with pytest.raises(FetchError, match="damaged"):
        await files.continue_file(URL, target, "0" * 40, pauses=())
    server.asked.clear()
    await files.continue_file(URL, target, pauses=())
    assert target.read_bytes() == DATA and server.asked == [""]


async def test_a_file_that_was_whole_before_kt_ended_is_taken(server, tmp_path):
    target = tmp_path / "file"
    target.with_name("file.part").write_bytes(DATA)
    await files.continue_file(URL, target, pauses=())
    assert target.read_bytes() == DATA
