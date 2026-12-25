"""What ``web_search`` asks, what it makes of the answer, and when it falls back."""

import asyncio
import re

import httpx
import pytest

from kohakuterrarium.builtins.tools.web import ddgs_package, missing
from kohakuterrarium.builtins.tools.web import search as web_search
from kohakuterrarium.builtins.tools.web.search import (
    WebSearchTool,
    _search_session_metadata,
    _unwrap_ddg_redirect,
)
from kohakuterrarium.modules.tool.base import ToolConfig
from kohakuterrarium.utils.refusal import told_apart

DDG_PAGE = """
<div class="result">
  <a class="result__a" href="https://example.com/first">First &amp; only</a>
  <a class="result__snippet" href="...">First snippet body.</a>
</div>
<div class="result">
  <a class="result__a" href="https://example.org/second">Second result</a>
  <a class="result__snippet" href="...">Second <b>HTML</b> snippet.</a>
</div>
<div class="result">
  <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Ftarget.example%2Fpath%3Fq%3D1&amp;rut=abc">Wrapped</a>
  <a class="result__snippet" href="...">Third snippet.</a>
</div>
"""
SEARCHED = {"type": "web_search_call", "action": {"type": "search", "query": "q"}}
SOURCE = {"title": "Source", "url": "https://example.com/source"}


def _said(text, *annotations):
    part = {"type": "output_text", "text": text, "annotations": list(annotations)}
    return {"type": "message", "content": [part]}


async def _search(args=None, **options):
    tool = WebSearchTool(ToolConfig(extra=options))
    return await tool.execute({"query": "q", **(args or {})}, context=None)


async def test_the_page_of_duckduckgo_is_read(web):
    web.says(text=DDG_PAGE)
    result = await _search({"max_results": 3})
    assert re.findall(r"## \d\. (.*)\nURL: (.*)", result.output) == [
        ("First & only", "https://example.com/first"),
        ("Second result", "https://example.org/second"),
        ("Wrapped", "https://target.example/path?q=1"),
    ]
    assert "Second HTML snippet." in result.output
    assert "target.example" not in (await _search({"max_results": 2})).output
    web.says(text="<html></html>")
    assert (await _search()).output == "No results found."


@pytest.mark.parametrize(
    ("href", "target"),
    [
        ("https://example.com", "https://example.com"),
        (
            "//duckduckgo.com/l/?uddg=https%3A%2F%2Fa.b%2Fc&rut=xyz&s=1",
            "https://a.b/c",
        ),
    ],
)
def test_the_way_through_duckduckgo_is_left_out(href, target):
    assert _unwrap_ddg_redirect(href) == target


async def test_the_search_package_comes_before_the_page(web, monkeypatch):
    class Package:
        fails = False

        def __init__(self, **way):
            # Of the system: a proxy, or the file with its certificates.
            assert way.keys() <= {"proxy", "verify"}

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return None

        def text(self, _query, **_kwargs):
            if self.fails:
                raise RuntimeError("the package is down")
            return [{"title": "by the package", "href": "https://p.test/", "body": ""}]

    monkeypatch.setattr(ddgs_package, "DDGS", Package)
    web.says(text=DDG_PAGE)
    assert "by the package" in (await _search()).output and web.asked == []
    Package.fails = True
    assert "First snippet body." in (await _search()).output
    web.says(500)
    assert told_apart((await _search()).error)[0].kind == "away"


async def test_nothing_to_search_for_asks_nobody(web):
    assert (await _search({"query": ""})).error and web.asked == []


@pytest.mark.parametrize(
    ("annotation", "sources"),
    [
        ({"type": "url_citation", **SOURCE}, [SOURCE]),
        ({"type": "url_citation", "url": "javascript:alert(1)", "title": "bad"}, []),
        ({"type": "file_reference", **SOURCE}, []),
    ],
)
async def test_only_a_citation_of_a_page_is_a_source(web, annotation, sources):
    web.says(json={"output": [SEARCHED, _said("Grounded answer.", annotation)]})
    result = await _search(backend="deepseek")
    (request,) = web.requests
    assert request.headers["Authorization"] == "Bearer test-secret"
    assert web.bodies[0]["tool_choice"] == {"type": "web_search"}
    assert "Grounded answer." in result.output
    assert result.metadata["sources"] == sources
    assert (annotation["url"] in result.output) is bool(sources)
    assert result.metadata["citation_status"] == ("verified" if sources else "none")
    assert "test-secret" not in repr(result)


async def test_a_link_in_the_answer_is_marked_as_not_checked(web):
    web.says(json={"output": [SEARCHED], "output_text": "Read https://e.test/text"})
    result = await _search(backend="deepseek")
    assert "https://e.test/text" in result.output
    assert "unverified provider text" in result.output
    assert result.metadata["citation_status"] == "unverified_text"


def _incomplete(reason, **more):
    return {
        "status": "incomplete",
        "incomplete_details": {"reason": reason},
        "output": [SEARCHED],
        **more,
    }


async def test_half_an_answer_is_given_as_half_an_answer(web):
    web.says(json=_incomplete("max_output_tokens", output_text="Partial answer."))
    result = await _search(backend="deepseek")
    assert "Partial answer." in result.output
    assert "Incomplete DeepSeek response: max_output_tokens" in result.output
    assert result.metadata["incomplete_reason"] == "max_output_tokens"


def _failed(code):
    return {"status": "failed", "error": {"code": code}, "output": []}


@pytest.mark.parametrize(
    ("status", "answer", "said", "passes"),
    [
        (200, [], "invalid response", True),
        (200, _failed("rate_limit_error"), "rate_limit_error", True),
        (503, {}, "does not answer", True),
        (200, _failed("authentication_error"), "authentication_error", False),
        (200, _incomplete("content_filter"), "content_filter", False),
        (200, {"output": [_said("Invented")]}, "no web search call", False),
        (401, {}, "does not accept the key", False),
    ],
)
async def test_a_failure_that_passes_may_fall_back(web, status, answer, said, passes):
    def reply(request):
        if request.url.host == "api.deepseek.com":
            return httpx.Response(status, json=answer)
        return httpx.Response(200, text=DDG_PAGE)

    web.answer = reply
    assert said in (await _search(backend="deepseek")).error
    result = await _search(backend="deepseek", fallback="duckduckgo")
    if not passes:
        assert said in result.error
        return
    assert "First snippet body." in result.output
    assert result.metadata["fallback_from"] == "deepseek"
    assert said in result.metadata["fallback_reason"]


async def test_what_the_user_has_to_repair_does_not_fall_back(web, monkeypatch):
    options = {"backend": "deepseek", "fallback": "duckduckgo"}
    flash = await _search(**options, deepseek_model="deepseek-v4-flash")
    assert "Flash does not execute" in flash.error and "deepseek_api" in flash.error
    monkeypatch.setattr(web_search, "get_api_key", lambda _provider: "")
    assert "API key is not configured" in (await _search(**options)).error
    assert web.asked == []


@pytest.mark.parametrize(
    ("status", "fallback", "said", "kind"),
    [
        (200, "none", "Body", ""),
        (429, "none", "", "busy"),
        (429, "duckduckgo", "First snippet body.", ""),
        (401, "duckduckgo", "", "key"),
        (402, "duckduckgo", "", "credit"),
    ],
)
async def test_the_direct_search_of_deepseek(web, status, fallback, said, kind):
    found = {"summary": "Summary", "snippet": "Snippet", "content": "Body", **SOURCE}

    def reply(request):
        if request.url.host == "api.deepseek.com":
            return httpx.Response(status, json={"results": [found]})
        return httpx.Response(200, text=DDG_PAGE)

    web.answer = reply
    result = await _search(
        {"limit": 2, "ori_question": "Original", "need_content": None},
        backend="deepseek_api",
        fallback=fallback,
        need_content=True,
        localization="203.0.113.1",
    )
    if said:
        assert said in result.output
    else:
        assert told_apart(result.error)[0].kind == kind
    assert web.requests[0].url.path == "/v1/tools/search"
    assert len(web.requests) == (2 if (status, fallback) == (429, "duckduckgo") else 1)


@pytest.mark.parametrize(
    "args",
    [
        {"max_results": True},
        {"max_results": 1.5},
        {"max_results": 0},
        {"max_results": 51},
        {"query": "x" * 129},
        {"region": "us-en"},
    ],
)
async def test_arguments_the_direct_search_cannot_take_are_not_sent(web, args):
    assert (await _search(args, backend="deepseek_api")).error and web.asked == []


@pytest.mark.parametrize(
    ("extra", "accepted"),
    [
        ({"need_content": False, "ori_question": None}, True),
        ({"need_content": None}, True),
        ({"need_content": "false", "ori_question": ""}, True),
        ({"need_content": True}, False),
        ({"ori_question": "Original question"}, False),
        ({"need_content": 0}, False),
        ({"need_content": "invalid"}, False),
    ],
)
async def test_a_filled_call_that_asks_for_nothing_special_works(web, extra, accepted):
    web.says(text=DDG_PAGE)
    assert (await _search(extra, need_content=True)).success is accepted
    assert bool(web.asked) is accepted


async def test_a_running_search_keeps_the_fallback_it_began_with(web):
    entered, release = asyncio.Event(), asyncio.Event()

    async def reply(_request):
        entered.set()
        await release.wait()
        return httpx.Response(503)

    web.answer = reply
    tool = WebSearchTool(ToolConfig(extra={"backend": "deepseek_api"}))
    task = asyncio.create_task(tool.execute({"query": "q"}, context=None))
    await entered.wait()
    tool.refresh_runtime_options({"backend": "duckduckgo", "fallback": "duckduckgo"})
    release.set()
    assert told_apart((await task).error)[0].kind == "away"
    assert web.asked == ["api.deepseek.com"]


async def test_the_codex_search_and_its_failure(web, monkeypatch):
    class Codex:
        fails = False

        def __init__(self, model):
            self.model = model

        async def search(self, *_args):
            if self.fails:
                raise web_search.CodexSearchOperationalError("rate limited")
            return web_search.SearchResponse(
                "codex result", metadata={"model": self.model}
            )

    monkeypatch.setattr(web_search, "CodexSubscriptionSearchBackend", Codex)
    monkeypatch.setattr(missing, "codex_search_available", lambda: True)
    chosen = WebSearchTool().validate_runtime_options(
        {"backend": "codex", "codex_model": "gpt-6.2-sol"}
    )
    result = await _search(**chosen)
    assert (result.output, result.metadata["model"]) == (
        "codex result",
        "gpt-6.2-sol",
    )
    Codex.fails = True
    assert (await _search(backend="codex")).error == "rate limited"
    web.says(text=DDG_PAGE)
    fallback = await _search(backend="codex", fallback="duckduckgo")
    assert fallback.metadata["fallback_from"] == "codex"


def test_what_the_settings_offer(monkeypatch):
    tool = WebSearchTool(ToolConfig(extra={"deepseek_model": "deepseek-v4-flash"}))
    assert tool.validate_runtime_options() == {"deepseek_model": "deepseek-flash"}
    with pytest.raises(ValueError, match="must be one of"):
        tool.validate_runtime_options({"codex_model": "unrecognized-model"})
    # An option saved for a model that is gone or has a newer one means that one.
    for saved, now in (
        ("gpt-5.6-terra", "gpt-6.1-terra"),
        ("gpt-6-sol", "gpt-6.2-sol"),
    ):
        options = ToolConfig(extra={"codex_model": saved})
        assert WebSearchTool(options).codex_model == now
    monkeypatch.setattr(missing, "has_api_key", lambda _provider: False)
    monkeypatch.setattr(missing, "codex_search_available", lambda: False)
    backend = tool.runtime_option_schema()["backend"]
    assert set(backend["disabled_values"]) == {"codex", "deepseek", "deepseek_api"}
    with pytest.raises(ValueError, match="Codex subscription is not connected"):
        tool.validate_runtime_options({"backend": "codex"})
    assert tool.backend == "duckduckgo"


def test_the_session_keeps_where_an_answer_came_from():
    given = {
        "citation_status": "grounded",
        "consulted_sources": [SOURCE, {"title": 1}],
        "secret": "x",
    }
    assert _search_session_metadata(given) == {
        "citation_status": "grounded",
        "consulted_sources": [SOURCE],
    }
