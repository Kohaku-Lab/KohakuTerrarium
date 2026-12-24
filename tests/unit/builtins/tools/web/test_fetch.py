"""Fetch backend selection, bounded content, and fallback boundaries."""

import asyncio
import sys

import httpx
import pytest

from kohakuterrarium.builtins.tools.web import deepseek as deepseek_web
from kohakuterrarium.builtins.tools.web import missing
from kohakuterrarium.builtins.tools.web import fetch as web_fetch
from kohakuterrarium.builtins.tools.web.fetch import WebFetchTool
from kohakuterrarium.modules.tool.base import ToolConfig
from kohakuterrarium.utils.refusal import told_apart


@pytest.fixture
def fetch_http(monkeypatch):
    original = httpx.AsyncClient
    monkeypatch.setattr(deepseek_web, "get_api_key", lambda provider: "test-secret")
    monkeypatch.setattr(deepseek_web, "_NEXT_REQUEST", {})

    def install(handler):
        monkeypatch.setattr(
            deepseek_web.httpx,
            "AsyncClient",
            lambda **kw: original(transport=httpx.MockTransport(handler), **kw),
        )

    return install


async def test_deepseek_fetch_truncates_and_records_provenance(fetch_http):
    fetch_http(
        lambda request: httpx.Response(
            200, json={"title": "Article", "content": "# Page\n" + "x" * 200}
        )
    )
    tool = WebFetchTool(ToolConfig(extra={"backend": "deepseek"}))
    result = await tool._execute({"url": "example.com", "max_length": 30})
    assert result.success
    assert len(result.output) == 30 and result.output.endswith("[truncated]")
    assert result.metadata["session_metadata"]["title"] == "Article"
    assert result.metadata["session_metadata"]["backend"] == "deepseek"
    assert result.metadata["url"] == "https://example.com"
    assert "test-secret" not in repr(result)


async def test_default_preserves_auto_chain(monkeypatch):
    called = []

    async def crawl(url):
        called.append("crawl4ai")
        raise web_fetch._SkipBackend

    async def extract(url):
        called.append("trafilatura")
        return "page text"

    monkeypatch.setattr(web_fetch, "_fetch_crawl4ai", crawl)
    monkeypatch.setattr(web_fetch, "_fetch_trafilatura", extract)
    result = await WebFetchTool()._execute({"url": "https://example.com"})
    assert result.output == "page text"
    assert called == ["crawl4ai", "trafilatura"]
    assert result.metadata["requested_backend"] == "auto"
    assert result.metadata["backend"] == "trafilatura"


@pytest.mark.parametrize(
    "status, kind",
    [(401, "key"), (402, "credit"), (403, "refused"), (404, "empty"), (400, "refused")],
)
async def test_terminal_errors_never_fallback(fetch_http, monkeypatch, status, kind):
    calls = []

    def handle(request):
        calls.append(request)
        return httpx.Response(status)

    async def unexpected(url):
        pytest.fail("terminal failure fell back")

    fetch_http(handle)
    monkeypatch.setattr(web_fetch, "_fetch_crawl4ai", unexpected)
    tool = WebFetchTool(ToolConfig(extra={"backend": "deepseek", "fallback": "auto"}))
    result = await tool._execute({"url": "https://example.com"})
    assert told_apart(result.error)[0].kind == kind
    assert len(calls) == 1


@pytest.mark.parametrize("fallback", ["none", "auto"])
async def test_transient_fallback_is_explicit(fetch_http, monkeypatch, fallback):
    fetch_http(lambda request: httpx.Response(503))
    monkeypatch.setattr(deepseek_web, "MAX_ATTEMPTS", 1)
    called = []

    async def crawl(url):
        called.append(url)
        return "Recovered page"

    monkeypatch.setattr(web_fetch, "_fetch_crawl4ai", crawl)
    result = await WebFetchTool(
        ToolConfig(extra={"backend": "deepseek", "fallback": fallback})
    )._execute({"url": "https://example.com"})
    if fallback == "none":
        assert told_apart(result.error)[0].kind == "away" and called == []
    else:
        assert result.output == "Recovered page"
        assert result.metadata["fallback_from"] == "deepseek"
        assert result.metadata["backend"] == "crawl4ai"
        assert called == ["https://example.com"]


@pytest.mark.parametrize(
    "args",
    [
        {"url": ""},
        {"url": 1},
        {"url": "ftp://example.com"},
        {"url": "https://user:pass@example.com"},
        {"url": "example.com", "max_length": 0},
        {"url": "example.com", "max_length": True},
        {"url": "example.com", "max_length": 100001},
    ],
)
async def test_invalid_args_fail_before_network(fetch_http, args):
    fetch_http(lambda request: pytest.fail("invalid input reached HTTP"))
    assert not (
        await WebFetchTool(ToolConfig(extra={"backend": "deepseek"}))._execute(args)
    ).success


async def test_cancel_never_triggers_fallback(fetch_http, monkeypatch):
    started = asyncio.Event()

    async def handle(request):
        started.set()
        await asyncio.Event().wait()

    async def unexpected(url):
        pytest.fail("cancel triggered fallback")

    fetch_http(handle)
    monkeypatch.setattr(web_fetch, "_fetch_crawl4ai", unexpected)
    tool = WebFetchTool(ToolConfig(extra={"backend": "deepseek", "fallback": "auto"}))
    task = asyncio.create_task(tool._execute({"url": "https://example.com"}))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


def test_missing_key_disables_deepseek(monkeypatch):
    monkeypatch.setattr(missing, "has_api_key", lambda provider: False)
    tool = WebFetchTool()
    assert tool.backend == "auto"
    with pytest.raises(ValueError, match="key is not configured"):
        tool.validate_runtime_options({"backend": "deepseek"})


class _Policy:
    """A network policy that refuses one port."""

    def __init__(self, closed_port):
        self.closed_port = closed_port
        self.seen = []

    def check(self, host, port):
        self.seen.append((host, port))
        return "refused here" if port == self.closed_port else None


@pytest.fixture
def redirecting_site(monkeypatch):
    """A site that redirects to a local port, read without optional extractors."""

    def handler(request):
        if request.url.host == "site.test":
            return httpx.Response(302, headers={"Location": "http://127.0.0.1:8001/x"})
        if request.url.host == "r.jina.ai":
            return httpx.Response(503)
        return httpx.Response(200, text="<p>local api</p>")

    for name in ("crawl4ai", "trafilatura"):
        monkeypatch.setitem(sys.modules, name, None)
    original = httpx.AsyncClient
    monkeypatch.setattr(
        web_fetch.httpx,
        "AsyncClient",
        lambda **kw: original(transport=httpx.MockTransport(handler), **kw),
    )


def _context(policy):
    services = {"network_policy": policy} if policy is not None else {}
    return type("Ctx", (), {"runtime_services": services})()


async def test_a_redirect_to_a_refused_address_is_not_followed(redirecting_site):
    policy = _Policy(closed_port=8001)
    result = await WebFetchTool().execute(
        {"url": "http://site.test/"}, context=_context(policy)
    )
    assert result.error == (
        "SandboxViolation[network]: web_fetch: 127.0.0.1:8001: refused here"
    )
    asked = [hop for hop in policy.seen if hop[0] != "r.jina.ai"]
    assert asked == [("site.test", 80), ("127.0.0.1", 8001)]


async def test_a_redirect_the_policy_allows_is_followed(redirecting_site):
    result = await WebFetchTool().execute(
        {"url": "http://site.test/"}, context=_context(_Policy(closed_port=9))
    )
    assert "local api" in result.output


async def test_without_a_policy_redirects_are_followed(redirecting_site):
    result = await WebFetchTool().execute({"url": "http://site.test/"})
    assert "local api" in result.output
    result = await WebFetchTool().execute(
        {"url": "http://site.test/"}, context=_context(None)
    )
    assert "local api" in result.output
