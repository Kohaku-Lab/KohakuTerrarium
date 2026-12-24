"""``llm/grok/video.py``: a video is asked for, waited for and fetched."""

from contextlib import asynccontextmanager

import pytest

from kohakuterrarium.llm.grok.media import GrokMediaError, GrokMediaResponse
from kohakuterrarium.llm.grok.video import GrokVideoClient
from tests.unit.llm.grok.conftest import OPENCODE

RESULT = "https://vidgen.x.ai/result.mp4"
DONE = {"status": "done", "video": {"url": RESULT, "duration": 8}}


class Media:
    """Takes the request, then gives each of ``statuses`` in turn."""

    def __init__(self, *statuses):
        self.statuses, self.calls = list(statuses), []

    @asynccontextmanager
    async def request_session(self):
        yield self

    async def request_json(self, method, path, *, payload=None, token=None, operation):
        self.calls.append((path, payload, token))
        first = path == "videos/generations"
        data = {"request_id": "req-1"} if first else self.statuses.pop(0)
        return GrokMediaResponse(data=data, token=OPENCODE)

    async def download_bytes(self, url, *, max_bytes):
        assert url == RESULT
        return b"mp4", "video/mp4"


async def test_a_video_is_waited_for_with_the_login_that_asked_and_logged_without_words(
    caplog,
):
    media, sleeps = Media({"status": "pending"}, DONE), []

    async def sleep(delay):
        sleeps.append(delay)

    client = GrokVideoClient(media=media, poll_interval=0.25, sleep=sleep)
    picture = "data:image/png;base64,abc"
    ask = {"prompt": "private prompt", "duration": 8, "resolution": "720p"}
    with caplog.at_level("DEBUG"):
        result = await client.generate({**ask, "input_image": picture})
    assert (result.content, result.duration, sleeps) == (b"mp4", 8, [0.25])
    (path, payload, _), *polls = media.calls
    assert path == "videos/generations"
    assert payload["resolution"] == "720p" and payload["image"] == {"url": picture}
    assert [token for *_, token in polls] == [OPENCODE, OPENCODE]
    logged = repr([vars(record) for record in caplog.records])
    assert "submitted" in logged and "completed" in logged
    for private in ("private prompt", OPENCODE.access_token, RESULT):
        assert private not in logged


async def test_a_failure_ends_the_waiting_with_its_reason():
    error = {"code": "invalid_argument", "message": "bad image [WKE=invalid_image]"}
    client = GrokVideoClient(media=Media({"status": "failed", "error": error}))
    with pytest.raises(GrokMediaError, match="code=invalid_argument:invalid_image"):
        await client.generate({"prompt": "cat"})


async def test_the_waiting_has_an_end():
    times = iter([0.0, 11.0])
    media = Media({"status": "pending"})
    client = GrokVideoClient(media=media, poll_timeout=10.0, clock=lambda: next(times))
    with pytest.raises(GrokMediaError, match="polling timeout"):
        await client.generate({"prompt": "cat"})


async def test_too_long_a_video_is_refused_before_the_request():
    media = Media()
    with pytest.raises(ValueError, match="between 1 and 15"):
        await GrokVideoClient(media=media).generate({"prompt": "cat", "duration": 16})
    assert media.calls == []
