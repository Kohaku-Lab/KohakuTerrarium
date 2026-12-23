"""What the web and media tools contact stays inside the sandbox's network policy.

Every call passes a real ``SandboxPlugin`` the way the executor calls a tool;
the transport records each request and answers it, so nothing leaves the process.
"""

import asyncio
import sys
from types import ModuleType, SimpleNamespace

import httpx
import pytest

from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin
from kohakuterrarium.builtins.tools.media.grok_image_gen import GrokImageGenTool
from kohakuterrarium.builtins.tools.media.image_gen import ImageGenTool
from kohakuterrarium.builtins.tools.media.video_gen import VideoGenTool
from kohakuterrarium.builtins.tools.web import deepseek as deepseek_web
from kohakuterrarium.builtins.tools.web import fetch as web_fetch
from kohakuterrarium.builtins.tools.web import search_duckduckgo
from kohakuterrarium.builtins.tools.web.fetch import WebFetchTool
from kohakuterrarium.builtins.tools.web.search import WebSearchTool
from kohakuterrarium.llm.codex.web_search import CodexSearchOperationalError
from kohakuterrarium.llm.message import ImagePart
from kohakuterrarium.modules.plugin.base import PluginBlockError
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.modules.tool.base import ToolConfig, ToolContext

DDG_PAGE = '<a class="result__a" href="https://found.test/">Found</a>'


async def _call(tool, args, tmp_path, sandbox=None, agent=None):
    """``tool`` called behind ``sandbox``, with the services it publishes."""
    context = ToolContext(
        agent_name="a", session=None, working_dir=tmp_path, agent=agent
    )
    manager = PluginManager()
    if sandbox is not None:
        manager.register(sandbox)
        context.runtime_services = sandbox.runtime_services(context)
    call = manager.wrap_method(
        "pre_tool_execute",
        "post_tool_execute",
        tool.execute,
        input_kwarg="args",
        extra_kwargs={"tool_name": tool.tool_name, "tool": tool},
    )
    return await call(args, context=context)


@pytest.fixture
def web(monkeypatch):
    """The web: ``web.answer`` replies to a request, ``web.asked`` are the hosts."""
    site = SimpleNamespace(asked=[], answer=lambda request: httpx.Response(404))
    original = httpx.AsyncClient

    def handle(request):
        site.asked.append(request.url.host)
        return site.answer(request)

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kw: original(**{**kw, "transport": httpx.MockTransport(handle)}),
    )
    monkeypatch.setattr(deepseek_web, "get_api_key", lambda provider: "key")
    monkeypatch.setattr(deepseek_web, "_NEXT_REQUEST", {})
    monkeypatch.setitem(sys.modules, "crawl4ai", None)
    return site


def _status_page(request):
    """A page without an article; the reader service would return its text."""
    if request.url.host == "r.jina.ai":
        return httpx.Response(200, text="read by a third party " * 10)
    return httpx.Response(200, text="<p>status ok</p>")


@pytest.fixture
def no_article(monkeypatch):
    """trafilatura finds no article, as on a JSON or status page."""
    trafilatura = ModuleType("trafilatura")
    trafilatura.extract = lambda *a, **kw: None
    monkeypatch.setitem(sys.modules, "trafilatura", trafilatura)


URL = "https://example.com/status?token=secret"


async def test_the_reader_service_is_skipped_when_the_policy_refuses_it(
    web, no_article, tmp_path
):
    web.answer = _status_page
    sandbox = SandboxPlugin(network_allowlist=["example.com"])
    result = await _call(WebFetchTool(), {"url": URL}, tmp_path, sandbox)

    assert set(web.asked) == {"example.com"}
    assert "status ok" in result.output
    assert result.metadata["backend"] == "httpx"


@pytest.mark.parametrize(
    "sandbox",
    [
        None,
        SandboxPlugin(),
        SandboxPlugin(network_allowlist=["example.com", "r.jina.ai"]),
    ],
    ids=["no sandbox", "no allowlist", "allowed"],
)
async def test_the_reader_service_is_used_where_it_is_allowed(
    web, no_article, tmp_path, sandbox
):
    web.answer = _status_page
    result = await _call(WebFetchTool(), {"url": URL}, tmp_path, sandbox)
    assert "read by a third party" in result.output
    assert result.metadata["backend"] == "jina"


async def test_a_redirect_of_the_reader_service_is_judged_too(
    web, no_article, tmp_path
):
    def answer(request):
        if request.url.host == "r.jina.ai":
            return httpx.Response(302, headers={"Location": "https://other.test/x"})
        return _status_page(request)

    web.answer = answer
    sandbox = SandboxPlugin(network_allowlist=["example.com", "r.jina.ai"])
    result = await _call(WebFetchTool(), {"url": URL}, tmp_path, sandbox)
    assert "other.test" not in web.asked
    assert result.metadata["backend"] == "httpx"


async def test_the_policy_of_one_fetch_does_not_outlive_it(web, no_article, tmp_path):
    web.answer = _status_page
    sandbox = SandboxPlugin(network_allowlist=["example.com"])
    await _call(WebFetchTool(), {"url": URL}, tmp_path, sandbox)
    assert "read by a third party" in await web_fetch._fetch_jina(URL)


async def test_deepseek_fetch_names_the_host_to_allow(web, tmp_path):
    tool = WebFetchTool(ToolConfig(extra={"backend": "deepseek"}))
    sandbox = SandboxPlugin(network_allowlist=["example.com"])
    with pytest.raises(PluginBlockError, match="'api.deepseek.com' not allowlisted"):
        await _call(tool, {"url": URL}, tmp_path, sandbox)
    assert web.asked == []

    web.answer = lambda r: httpx.Response(200, json={"title": "t", "content": "page"})
    sandbox = SandboxPlugin(network_allowlist=["example.com", "api.deepseek.com"])
    result = await _call(tool, {"url": URL}, tmp_path, sandbox)
    assert result.output == "page"


@pytest.mark.parametrize(
    ("backend", "host"),
    [
        ("codex", "chatgpt.com"),
        ("deepseek", "api.deepseek.com"),
        ("deepseek_api", "api.deepseek.com"),
        ("duckduckgo", "duckduckgo.com"),
    ],
)
async def test_each_search_backend_needs_its_own_host(web, tmp_path, backend, host):
    tool = WebSearchTool(ToolConfig(extra={"backend": backend}))
    others = {"chatgpt.com", "api.deepseek.com", "duckduckgo.com"} - {host}
    with pytest.raises(PluginBlockError, match=f"host '{host}' not allowlisted"):
        await _call(
            tool, {"query": "q"}, tmp_path, SandboxPlugin(network_allowlist=[*others])
        )
    assert web.asked == []


async def test_the_search_fallback_is_refused_with_the_host_to_allow(
    web, tmp_path, monkeypatch
):
    class Down:
        def __init__(self, model):
            pass

        async def search(self, *args):
            raise CodexSearchOperationalError("codex is down")

    monkeypatch.setattr(
        "kohakuterrarium.builtins.tools.web.search.CodexSubscriptionSearchBackend", Down
    )
    monkeypatch.setattr(search_duckduckgo, "DDGS", None)
    monkeypatch.setattr("kohakuterrarium.builtins.tools.web.search.DDGS", None)
    web.answer = lambda request: httpx.Response(200, text=DDG_PAGE)
    tool = WebSearchTool(
        ToolConfig(extra={"backend": "codex", "fallback": "duckduckgo"})
    )
    sandbox = SandboxPlugin(network_allowlist=["chatgpt.com"])
    result = await _call(tool, {"query": "q"}, tmp_path, sandbox)
    assert web.asked == []
    assert "codex is down" in result.error
    assert "'duckduckgo.com' not allowlisted" in result.error

    sandbox = SandboxPlugin(network_allowlist=["chatgpt.com", "duckduckgo.com"])
    result = await _call(tool, {"query": "q"}, tmp_path, sandbox)
    assert "found.test" in result.output


@pytest.fixture
def ddgs_backends(monkeypatch):
    """The engine choice each search hands to the ``ddgs`` package."""
    chosen = []

    class Recorder:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return None

        def text(self, query, **kwargs):
            chosen.append(kwargs.get("backend"))
            return [{"title": "t", "href": "https://found.test/", "body": "b"}]

    monkeypatch.setattr(search_duckduckgo, "DDGS", Recorder)
    return chosen


@pytest.mark.parametrize(
    ("sandbox", "engines"),
    [
        (None, None),
        (SandboxPlugin(), None),
        (SandboxPlugin(network_allowlist=["duckduckgo.com"]), {"duckduckgo"}),
        (
            SandboxPlugin(network_allowlist=["duckduckgo.com", "search.brave.com"]),
            {"duckduckgo", "brave"},
        ),
    ],
    ids=["no sandbox", "no allowlist", "duckduckgo", "duckduckgo and brave"],
)
async def test_the_search_package_asks_only_allowed_engines(
    ddgs_backends, tmp_path, sandbox, engines
):
    pytest.importorskip("ddgs")
    await _call(WebSearchTool(), {"query": "q"}, tmp_path, sandbox)
    [chosen] = ddgs_backends
    assert (chosen and set(chosen.split(","))) == engines


async def test_a_redirect_of_the_search_page_is_judged(web, tmp_path, monkeypatch):
    monkeypatch.setattr("kohakuterrarium.builtins.tools.web.search.DDGS", None)
    web.answer = lambda request: httpx.Response(
        302, headers={"Location": "https://other.test/"}
    )
    sandbox = SandboxPlugin(network_allowlist=["duckduckgo.com"])
    result = await _call(WebSearchTool(), {"query": "q"}, tmp_path, sandbox)
    assert web.asked == ["html.duckduckgo.com"]
    assert "other.test" in result.error


class _Images:
    """An image service that records whether it was asked."""

    base_url = "https://images.example/v1"

    def __init__(self):
        self.asked = 0

    async def generate(self, *args, **kwargs):
        self.asked += 1
        return [ImagePart(url="data:image/png;base64,iVBORw0KGgo=")]


async def test_image_gen_needs_the_host_of_the_service_it_uses(tmp_path):
    client = _Images()
    tool = ImageGenTool(client=client)
    sandbox = SandboxPlugin(network_allowlist=["example.com"])
    result = await _call(tool, {"prompt": "a cat"}, tmp_path, sandbox)
    assert client.asked == 0
    assert "'images.example' not allowlisted" in result.error

    for sandbox in (
        None,
        SandboxPlugin(),
        SandboxPlugin(network_allowlist=["images.example"]),
    ):
        result = await _call(tool, {"prompt": "a cat"}, tmp_path, sandbox)
        assert result.error is None
    assert client.asked == 3


@pytest.mark.parametrize("tool_class", [GrokImageGenTool, VideoGenTool])
async def test_the_xai_tools_need_the_xai_host(tmp_path, tool_class):
    client = _Images()
    sandbox = SandboxPlugin(network_allowlist=["example.com"])
    with pytest.raises(PluginBlockError, match="'api.x.ai' not allowlisted"):
        await _call(tool_class(client=client), {"prompt": "x"}, tmp_path, sandbox)
    assert client.asked == 0


@pytest.fixture
async def two_servers():
    """A site on one local port that sends its visitors to another port."""
    asked = []

    async def serve(name, answer):
        async def handle(reader, writer):
            await reader.readuntil(b"\r\n\r\n")
            asked.append(name)
            writer.write(answer().encode())
            await writer.drain()
            writer.close()

        server = await asyncio.start_server(handle, "127.0.0.1", 0)
        return server, server.sockets[0].getsockname()[1]

    head = "Connection: close\r\nContent-Length: "
    other, other_port = await serve(
        "other", lambda: f"HTTP/1.1 200 OK\r\n{head}14\r\n\r\nthe other page"
    )
    site, site_port = await serve(
        "site",
        lambda: (
            f"HTTP/1.1 302 Found\r\nLocation: http://127.0.0.1:{other_port}/\r\n"
            f"{head}0\r\n\r\n"
        ),
    )
    async with site, other:
        yield SimpleNamespace(asked=asked, site=site_port, other=other_port)


@pytest.fixture
def browser_backend(monkeypatch):
    """A ``crawl4ai`` whose browser is an HTTP client behind the proxy it is given."""

    class Crawler:
        def __init__(self, config, logger):
            self._proxy = (config.proxy_config or {}).get("server")

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return None

        async def arun(self, url, config):
            async with httpx.AsyncClient(
                proxy=self._proxy, follow_redirects=True, trust_env=False
            ) as client:
                page = await client.get(url)
            return SimpleNamespace(
                success=True,
                html="",
                markdown=page.text,
                redirected_url=str(page.url),
            )

    crawl4ai = ModuleType("crawl4ai")
    crawl4ai.AsyncWebCrawler = Crawler
    crawl4ai.BrowserConfig = crawl4ai.CrawlerRunConfig = SimpleNamespace
    log = ModuleType("crawl4ai.async_logger")
    log.AsyncFileLogger = lambda path: None
    monkeypatch.setitem(sys.modules, "crawl4ai", crawl4ai)
    monkeypatch.setitem(sys.modules, "crawl4ai.async_logger", log)


async def test_the_browser_backend_connects_only_where_the_policy_allows(
    two_servers, browser_backend, tmp_path, monkeypatch
):
    monkeypatch.setattr(
        "kohakuterrarium.builtins.plugins.sandbox.plugin.host_api_ports",
        lambda: (two_servers.other,),
    )
    url = {"url": f"http://127.0.0.1:{two_servers.site}/"}
    result = await _call(WebFetchTool(), url, tmp_path, SandboxPlugin())
    assert two_servers.asked == ["site"]
    assert f"SandboxViolation[network]: web_fetch: 127.0.0.1:{two_servers.other}" in (
        result.error
    )

    for sandbox in (SandboxPlugin(host_api="allow"), None):
        result = await _call(WebFetchTool(), url, tmp_path, sandbox)
        assert result.output == "the other page"
        assert result.metadata["backend"] == "crawl4ai"
