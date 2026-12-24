"""``llm/grok/media.py``: requests for pictures and videos, and what may be fetched."""

import httpx
import pytest

from kohakuterrarium.llm.grok.auth import GrokToken
from kohakuterrarium.llm.grok.media import GrokMediaClient, GrokMediaError
from tests.unit.llm.grok.conftest import CLI, OPENCODE, RENEWED


def media(respond):
    return GrokMediaClient(transport=httpx.MockTransport(respond))


async def test_the_server_of_media_is_not_told_what_the_chat_server_is(logins):
    logins.found, seen = [CLI], []

    def respond(request):
        seen.append(request)
        return httpx.Response(200, json={"request_id": "req-1"})

    ask = {"model": "grok-imagine-video-1.5", "prompt": "cat"}
    await media(respond).request_json(
        "POST", "videos/generations", payload=ask, operation="video generation"
    )
    [request] = seen
    assert request.url == "https://api.x.ai/v1/videos/generations"
    sent = {name for name in CLI.extra_headers if name in request.headers}
    assert sent == {"X-XAI-Token-Auth"}


@pytest.mark.parametrize(
    ("token", "renewed", "used"),
    # A request that belongs to a login stays with it.
    [(CLI, RENEWED, "renewed"), (None, None, "of-opencode")],
)
async def test_a_refused_login_gives_way_to_the_next(logins, token, renewed, used):
    logins.found, logins.renewed, seen = [CLI, OPENCODE], renewed, []

    def respond(request):
        seen.append(request.headers["Authorization"])
        if len(seen) == 1:
            return httpx.Response(401, json={"error": "expired"})
        return httpx.Response(200, json={"id": "req-1"})

    response = await media(respond).request_json(
        "GET", "videos/req-1", token=token, operation="video polling"
    )
    assert response.data == {"id": "req-1"}
    assert response.token.access_token == used
    assert seen == ["Bearer of-cli", f"Bearer {used}"]
    assert logins.forced == 1


async def test_an_error_names_the_request_and_not_the_login_or_the_words(logins):
    logins.found = [GrokToken(access_token="secret-canary", source="grok-cli")]
    error = {"code": "invalid_argument", "message": "secret-canary invalid"}
    refusal = httpx.Response(
        400, json={"error": error}, headers={"x-request-id": "req-safe-1"}
    )
    with pytest.raises(GrokMediaError) as caught:
        await media(lambda _request: refusal).request_json(
            "POST",
            "videos/generations",
            payload={"prompt": "private prompt"},
            operation="video generation",
        )
    told = str(caught.value)
    assert "canary" not in told and "private" not in told
    for part in ("HTTP 400", "code=invalid_argument", "request_id=req-safe-1"):
        assert part in told


async def test_requests_that_belong_together_share_one_connection_that_is_closed():
    class Transport(httpx.AsyncBaseTransport):
        closed = 0

        async def handle_async_request(self, request):
            assert not self.closed
            return httpx.Response(200, json={"ok": True})

        async def aclose(self):
            Transport.closed += 1

    client = GrokMediaClient(transport=Transport())
    async with client.request_session() as session:
        for path in ("videos/generations", "videos/req-1"):
            await session.request_json("GET", path, token=OPENCODE, operation="video")
    assert Transport.closed == 1


@pytest.mark.parametrize(
    ("url", "size", "asked"),
    [
        ("https://attacker.example/video.mp4", 1, 0),
        ("https://vidgen.x.ai/video.mp4", 5, 1),
    ],
)
async def test_only_files_of_xai_and_only_so_many_bytes(url, size, asked):
    seen = []

    def respond(request):
        seen.append(request)
        body = httpx.ByteStream(b"x" * size)  # Without a content length.
        return httpx.Response(200, stream=body, headers={"content-type": "video/mp4"})

    with pytest.raises(GrokMediaError, match="media download"):
        await media(respond).download_bytes(url, max_bytes=4)
    assert len(seen) == asked
