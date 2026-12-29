"""What the web and media tools contact stays inside the sandbox's network policy.

Every call passes a real ``SandboxPlugin`` the way the executor calls a tool;
the transport records each request and answers it, so nothing leaves the process.
"""

from types import SimpleNamespace

import httpx
import pytest

from kohakuterrarium.browser.errors import NavigationBlockedError
from kohakuterrarium.builtins.plugins.sandbox import plugin as sandbox_plugin
from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin

from kohakuterrarium.builtins.tools.media.image_gen import ImageGenTool
from kohakuterrarium.builtins.tools.media.video_gen import VideoGenTool
from kohakuterrarium.builtins.tools.web import ddgs_package
from kohakuterrarium.builtins.tools.web.fetch import WebFetchTool
from kohakuterrarium.builtins.tools.web.page import ways
from kohakuterrarium.builtins.tools.web.search import WebSearchTool
from kohakuterrarium.llm.codex.web_search import CodexSearchOperationalError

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


def _status_page(request):
    """A page without an article; the reader service would return its text."""
    if request.url.host == "r.jina.ai":
        return httpx.Response(200, text="read by a third party " * 10)
    return httpx.Response(200, html="<p>status ok</p>")


@pytest.fixture
def no_article(monkeypatch):
    """trafilatura finds no article, as on a status page."""
    monkeypatch.setattr("trafilatura.extract", lambda *a, **kw: None)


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


async def test_a_page_that_leads_to_a_closed_port_is_not_followed(
    web, tmp_path, monkeypatch
):
    def answer(request):
        match request.url.host:
            case "site.test":
                there = {"Location": "http://127.0.0.1:8001/x"}
                return httpx.Response(302, headers=there)
            case "r.jina.ai":
                return httpx.Response(503)
        return httpx.Response(200, html="<p>local api</p>")

    web.answer = answer
    monkeypatch.setattr(sandbox_plugin, "host_api_ports", lambda: (8001,))
    url = {"url": "http://site.test/"}
    refused = await _call(WebFetchTool(), url, tmp_path, SandboxPlugin())
    assert "SandboxViolation[network]: web_fetch: 127.0.0.1:8001" in refused.error
    assert "127.0.0.1" not in web.asked
    for sandbox in (SandboxPlugin(host_api="allow"), None):
        result = await _call(WebFetchTool(), url, tmp_path, sandbox)
        assert "local api" in result.output


async def test_the_policy_of_one_fetch_does_not_outlive_it(web, no_article, tmp_path):
    web.answer = _status_page
    sandbox = SandboxPlugin(network_allowlist=["example.com"])
    await _call(WebFetchTool(), {"url": URL}, tmp_path, sandbox)
    assert "read by a third party" in await ways.by_reader(URL)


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
        def __init__(self, proxy=None, verify=True):
            """As the package takes them."""

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return None

        def text(self, query, **kwargs):
            chosen.append(kwargs.get("backend"))
            return [{"title": "t", "href": "https://found.test/", "body": "b"}]

    monkeypatch.setattr(ddgs_package, "DDGS", Recorder)
    return chosen


@pytest.mark.parametrize(
    ("sandbox", "engines"),
    [
        (None, None),
        (SandboxPlugin(), None),
        (SandboxPlugin(network_allowlist=["duckduckgo.com"]), {"duckduckgo"}),
        (
            SandboxPlugin(network_allowlist=["duckduckgo.com", "www.mojeek.com"]),
            {"duckduckgo", "mojeek"},
        ),
    ],
    ids=["no sandbox", "no allowlist", "duckduckgo", "duckduckgo and another"],
)
async def test_the_search_package_asks_only_allowed_engines(
    ddgs_backends, tmp_path, sandbox, engines
):
    pytest.importorskip("ddgs")
    await _call(WebSearchTool(), {"query": "q"}, tmp_path, sandbox)
    [chosen] = ddgs_backends
    # A release of the package may offer other engines than the one before.
    assert (chosen and set(chosen.split(","))) == (
        engines and engines & ddgs_package.ENGINES.keys()
    )


async def test_a_redirect_of_the_search_page_is_judged(web, tmp_path):
    web.answer = lambda request: httpx.Response(
        302, headers={"Location": "https://other.test/"}
    )
    sandbox = SandboxPlugin(network_allowlist=["duckduckgo.com"])
    result = await _call(WebSearchTool(), {"query": "q"}, tmp_path, sandbox)
    assert web.asked == ["html.duckduckgo.com"]
    assert "other.test" in result.error


class _Images:
    """A video service that records whether it was asked."""

    def __init__(self):
        self.asked = 0

    async def generate(self, *args, **kwargs):
        self.asked += 1


async def test_image_gen_needs_the_host_of_the_service_it_uses(tmp_path, web):
    web.answer = lambda _: httpx.Response(200, json={"data": [{"b64_json": "iVBO"}]})
    endpoint = ("https://images.example/v1", "sk-1")
    painter = SimpleNamespace(llm=SimpleNamespace(image_endpoint=endpoint))
    tool = ImageGenTool()
    sandbox = SandboxPlugin(network_allowlist=["example.com"])
    result = await _call(tool, {"prompt": "a cat"}, tmp_path, sandbox, painter)
    assert not web.asked
    assert "'images.example' not allowlisted" in result.error

    for sandbox in (
        None,
        SandboxPlugin(),
        SandboxPlugin(network_allowlist=["images.example"]),
    ):
        result = await _call(tool, {"prompt": "a cat"}, tmp_path, sandbox, painter)
        assert result.error is None
    assert web.asked == ["images.example"] * 3


async def test_the_xai_tools_need_the_xai_host(tmp_path):
    client = _Images()
    sandbox = SandboxPlugin(network_allowlist=["example.com"])
    with pytest.raises(PluginBlockError, match="'api.x.ai' not allowlisted"):
        await _call(VideoGenTool(client=client), {"prompt": "x"}, tmp_path, sandbox)
    assert client.asked == 0
    drawn = ImageGenTool(ToolConfig(extra={"model": "grok-imagine-image"}))
    result = await _call(drawn, {"prompt": "x"}, tmp_path, sandbox)
    assert "'api.x.ai' not allowlisted" in result.error


async def test_a_page_whose_script_leads_to_a_refused_address_is_refused(
    web, tmp_path, monkeypatch
):
    """Neither the page nor a third party gives what the sandbox refused the browser."""

    async def blocked(context, url):
        check = context.runtime_services["network_policy"].check
        raise NavigationBlockedError(check("other.test", 80))

    web.answer = lambda request: httpx.Response(200, html="<script>go()</script>")
    monkeypatch.setattr(ways.browser_program.PROGRAM, "uses", lambda: "chromium")
    monkeypatch.setattr(ways, "read_page_for", blocked)
    sandbox = SandboxPlugin(network_allowlist=["example.com", "r.jina.ai"])
    result = await _call(WebFetchTool(), {"url": URL}, tmp_path, sandbox)
    assert "SandboxViolation[network]: web_fetch:" in result.error
    assert set(web.asked) == {"example.com"}
