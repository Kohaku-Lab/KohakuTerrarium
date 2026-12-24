"""``llm/codex/web_search.py``: what is asked, and which links may be called sources."""

import json

import httpx
import pytest

from kohakuterrarium.llm.codex import web_search as search_mod
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.codex.web_search import (
    CodexSearchOperationalError,
    CodexSearchUnavailable,
    CodexSubscriptionSearchBackend,
)

COMPLETED = {"type": "response.completed", "response": {"status": "completed"}}


def words(text):
    return {"type": "response.output_text.delta", "delta": text}


def looked_at(*urls):
    sources = [{"type": "url", "url": url} for url in urls]
    action = {"type": "search", "query": "q", "sources": sources}
    return {"type": "web_search_call", "action": action}


def cited(url, title="Cited", kind="url_citation"):
    annotation = {"type": kind, "url": url, "title": title}
    return {"type": "message", "content": [{"annotations": [annotation]}]}


def done(item):
    return {"type": "response.output_item.done", "item": item}


class RefusedError(Exception):
    def __init__(self, status):
        super().__init__(f"HTTP {status}")
        self.status_code = status


@pytest.fixture
def backend(monkeypatch):
    """The search with a login, and a server that gives ``backend.answers`` in turn."""
    made = CodexSubscriptionSearchBackend()
    made.answers, made.asked, made.keys, made.closed = [], [], [], 0

    class Client:
        def __init__(self, *, api_key, http_client, **_options):
            made.keys.append(api_key)
            self.http, self.responses = http_client, self

        async def create(self, **request):
            made.asked.append(request)
            answer = made.answers.pop(0)
            if isinstance(answer, Exception):
                raise answer

            async def stream():
                for event in answer:
                    yield event

            return stream()

        async def close(self):
            made.closed += 1
            await self.http.aclose()

    async def login(_ended=None):
        return CodexTokens("renewed" if _ended else "token", "refresh")

    monkeypatch.setattr(search_mod, "valid_subscription_tokens", login)
    monkeypatch.setattr(search_mod, "refresh_subscription_tokens", login)
    monkeypatch.setattr(search_mod, "AsyncOpenAI", Client)
    return made


async def test_a_live_search_is_forced_and_its_answer_told(backend):
    usage = {
        "input_tokens": 11,
        "output_tokens": 7,
        "total_tokens": 18,
        "input_tokens_details": {"cached_tokens": 3},
    }
    response = {"status": "completed", "usage": usage}
    backend.answers = [
        [
            words("Current "),
            words("answer"),
            done(looked_at("https://a.example/x")),
            {"type": "response.completed", "response": response},
        ]
    ]
    result = await backend.search("KT latest", 3, "CN")
    [asked] = backend.asked
    assert asked["model"] == "gpt-5.6-luna"
    assert asked["tools"] == [{"type": "web_search", "external_web_access": True}]
    assert asked["tool_choice"] == {"type": "web_search"}
    assert asked["include"] == ["web_search_call.action.sources"]
    prompt = asked["input"][0]["content"][0]["text"]
    assert "KT latest" in prompt and "CN" in prompt
    assert backend.closed == 1
    assert "Current answer" in result.output
    assert result.sources == [{"title": "a.example", "url": "https://a.example/x"}]
    assert result.metadata["actions"] == [{"type": "search", "query": "q"}]
    assert result.metadata["usage"] == {
        "prompt_tokens": 11,
        "completion_tokens": 7,
        "total_tokens": 18,
        "cached_tokens": 3,
    }
    json.dumps(result.metadata)


A, B = "https://example.com/a", "https://example.com/b"
TRACKED = f"{A}?utm_source=openai"


@pytest.mark.parametrize(
    ("events", "limit", "urls", "status", "counts"),
    [
        # Counts: annotations, cited, consulted.
        ([done(cited(A)), done(cited(A))], 9, [A], "verified", (2, 1, 0)),
        ([done(looked_at(A))], 9, [A], "grounded", (0, 0, 1)),
        ([done(looked_at(A)), done(cited(B))], 1, [B], "verified", (1, 1, 0)),
        ([done(looked_at(A)), done(cited(B))], 9, [B, A], "verified", (1, 1, 1)),
        ([done(looked_at(TRACKED)), done(cited(A))], 1, [A], "verified", (1, 1, 1)),
        (
            [done(looked_at(f"{A}?page=1", f"{A}?page=2"))],
            9,
            [f"{A}?page=1", f"{A}?page=2"],
            "grounded",
            (0, 0, 2),
        ),
        ([done(cited(A, kind="file_reference"))], 9, [], "none", (1, 0, 0)),
        ([done(looked_at("ftp://example.com/a"))], 9, [], "none", (0, 0, 0)),
        ([words(f"raw {A}")], 9, [], "unverified_text", (0, 0, 0)),
    ],
)
async def test_cited_links_come_first_and_raw_ones_are_no_sources(
    backend, events, limit, urls, status, counts
):
    backend.answers = [[*events, COMPLETED]]
    result = await backend.search("q", limit, "")
    told = result.metadata
    assert [source["url"] for source in result.sources] == urls
    assert told["citation_status"] == status
    assert (
        told["annotation_count"],
        told["verified_source_count"],
        told["action_source_count"],
    ) == counts


@pytest.mark.parametrize(
    ("text", "warned"),
    [(f"see {A}.", False), (f"see {A} and https://other.example/page", True)],
)
async def test_links_that_nothing_confirms_are_said_to_be_so(backend, text, warned):
    backend.answers = [[words(text), done(cited(TRACKED)), COMPLETED]]
    result = await backend.search("q", 5, "")
    assert ("unverified" in result.output) is warned


async def test_sources_that_only_the_end_of_the_answer_names_count(backend):
    response = {"status": "completed", "output": [looked_at(A)]}
    backend.answers = [[{"type": "response.completed", "response": response}]]
    assert (await backend.search("q", 5, "")).sources[0]["url"] == A


def ended(kind):
    error = {"message": "backend unavailable"}
    return {"type": f"response.{kind}", "response": {"status": kind, "error": error}}


@pytest.mark.parametrize("before", [[], [words("partial")]])
async def test_a_failed_search_is_an_error_also_after_words(backend, before):
    backend.answers = [[*before, ended("failed")]]
    with pytest.raises(CodexSearchOperationalError, match="backend unavailable"):
        await backend.search("q", 5, "")
    assert backend.closed == 1


async def test_an_incomplete_search_gives_what_it_has_and_says_so(backend):
    backend.answers = [[words("partial"), ended("incomplete")], [ended("incomplete")]]
    result = await backend.search("q", 5, "")
    assert result.metadata["response_status"] == "incomplete"
    assert "Incomplete" in result.output and "partial" in result.output
    with pytest.raises(CodexSearchOperationalError):
        await backend.search("q", 5, "")


async def test_an_ended_login_is_renewed_once(backend):
    backend.answers = [RefusedError(401), [words("ok"), COMPLETED]]
    assert "ok" in (await backend.search("q", 5, "")).output
    assert backend.keys == ["token", "renewed"]
    backend.answers = [RefusedError(401), RefusedError(401)]
    with pytest.raises(CodexSearchUnavailable, match="kt login codex"):
        await backend.search("q", 5, "")


@pytest.mark.parametrize(
    ("refusal", "kind"),
    [
        (RefusedError(403), CodexSearchUnavailable),
        (RefusedError(400), CodexSearchUnavailable),
        (RefusedError(429), CodexSearchOperationalError),
        (RefusedError(503), CodexSearchOperationalError),
        (httpx.ConnectError("no route"), CodexSearchOperationalError),
    ],
)
async def test_what_may_work_later_differs_from_what_will_not(backend, refusal, kind):
    backend.answers = [refusal]
    with pytest.raises(kind):
        await backend.search("q", 5, "")


async def test_without_a_login_nothing_opens_and_the_command_is_named():
    with pytest.raises(CodexSearchUnavailable, match="kt login codex"):
        await CodexSubscriptionSearchBackend().search("query", 3, "")
