"""``llm/grok/provider.py``: whose login a chat uses, and what the server is told."""

import httpx
import pytest
from openai import APIStatusError, AsyncOpenAI
from openai.types.chat import ChatCompletionChunk

from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.llm.grok.auth import GrokToken
from kohakuterrarium.llm.grok.provider import GrokSubscriptionProvider
from kohakuterrarium.llm.openai import provider as openai_provider
from tests.helpers.models.chat_answers import answer
from tests.helpers.models.response_socket import turn
from tests.unit.llm.grok.conftest import CLI, OPENCODE, RENEWED

pytestmark = pytest.mark.real_llm_provider


@pytest.fixture
def server(monkeypatch):
    """The requests so far, and the status that each access token gets."""

    class Server:
        def __init__(self):
            self.requests, self.statuses = [], {}

        def respond(self, request):
            self.requests.append(request)
            status = self.statuses.get(self.tokens()[-1], 200)
            if status != 200:
                return httpx.Response(status, json={"error": {"message": "no"}})
            return answer(True, content="ok")

        def tokens(self):
            keys = [request.headers["authorization"] for request in self.requests]
            return [key.removeprefix("Bearer ") for key in keys]

    made = Server()

    def client(*, http_client, **options):
        transport = httpx.MockTransport(made.respond)
        return AsyncOpenAI(
            http_client=httpx.AsyncClient(transport=transport), **options
        )

    monkeypatch.setattr(openai_provider, "AsyncOpenAI", client)
    return made


def test_without_a_login_a_key_of_xai_is_not_taken_instead(logins, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "must-not-be-used")
    with pytest.raises(LLMNotConfiguredError, match="does not fall back"):
        GrokSubscriptionProvider()


async def test_a_chat_goes_to_the_server_of_the_cli_the_way_the_cli_asks(
    logins, server
):
    logins.found = [CLI]
    provider = GrokSubscriptionProvider(model="grok-test")
    provider.prompt_cache_key = "session-1"
    assert await turn(provider) == ["ok"]
    [request] = server.requests
    assert request.url == f"{CLI.base_url}/chat/completions"
    told = {**CLI.extra_headers, "x-grok-model-override": "grok-test"}
    told["x-grok-conv-id"] = "session-1"
    assert {name: request.headers.get(name) for name in told} == told
    assert b"prompt_cache_key" not in request.content
    assert provider.credential_source == "grok-cli"


async def test_a_change_of_the_cli_alone_is_used_too(logins, server):
    logins.found = [RENEWED]
    provider = GrokSubscriptionProvider()
    assert provider.reload_credentials() is False
    headers = {"x-grok-client-version": "1.0.6"}
    logins.found = [GrokToken("renewed", "grok-cli", extra_headers=headers)]
    assert provider.reload_credentials() is True
    await turn(provider)
    assert server.requests[0].headers["x-grok-client-version"] == "1.0.6"


@pytest.mark.parametrize(
    ("statuses", "renewed", "asked", "source"),
    [
        ({"of-cli": 401}, RENEWED, ["of-cli", "renewed"], "grok-cli"),
        ({"of-cli": 401}, None, ["of-cli", "of-opencode"], "opencode"),
        ({"of-cli": 401, "of-opencode": 401}, None, ["of-cli", "of-opencode"], None),
        # The login is good and the model is not for it.
        ({"of-cli": 403}, RENEWED, ["of-cli"], None),
    ],
)
async def test_a_refused_login_gives_way_to_the_next(
    logins, server, statuses, renewed, asked, source
):
    logins.found, logins.renewed = [CLI, OPENCODE], renewed
    server.statuses = statuses
    provider = GrokSubscriptionProvider()
    if source is None:
        with pytest.raises(APIStatusError):
            await turn(provider)
    else:
        assert await turn(provider) == ["ok"]
        assert provider.credential_source == source
    assert server.tokens() == asked
    assert logins.forced == (0 if 403 in statuses.values() else 1)


async def test_a_login_refused_for_one_model_stays_in_use(logins, server):
    logins.found, server.statuses = [CLI, OPENCODE], {"of-cli": 403}
    provider = GrokSubscriptionProvider()
    for _ in range(2):
        with pytest.raises(APIStatusError):
            await turn(provider)
    assert server.tokens() == ["of-cli", "of-cli"]


async def test_after_words_reached_the_reader_no_other_login_is_tried(logins, server):
    logins.found = [CLI, OPENCODE]
    provider = GrokSubscriptionProvider()

    class Late(Exception):
        status_code = 401

    async def create(**_request):
        server.requests.append(None)

        async def events():
            choice = {"index": 0, "delta": {"content": "partial"}}
            head = {"id": "r", "object": "chat.completion.chunk", "created": 0}
            whole = {**head, "model": "m", "choices": [choice]}
            yield ChatCompletionChunk.model_validate(whole)
            raise Late("late")

        return events()

    provider._client.chat.completions.create = create
    stream = provider.chat([{"role": "user", "content": "hi"}])
    assert await anext(stream) == "partial"
    with pytest.raises(Late):
        await anext(stream)
    assert len(server.requests) == 1
