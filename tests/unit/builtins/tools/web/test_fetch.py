"""Fetch backend selection, bounded content, and fallback boundaries."""

import asyncio
import re

import httpx
import pytest

from kohakuterrarium.builtins.tools.web import deepseek as deepseek_web
from kohakuterrarium.builtins.tools.web import missing
from kohakuterrarium.builtins.tools.web.fetch import WebFetchTool
from kohakuterrarium.builtins.tools.web.page import ways
from kohakuterrarium.builtins.tools.web.page.markdown import page_text
from kohakuterrarium.modules.tool.base import ToolConfig
from kohakuterrarium.utils.refusal import told_apart


@pytest.fixture(autouse=True)
def no_browser(monkeypatch):
    monkeypatch.setattr(ways.browser_program.PROGRAM, "uses", lambda: "")


@pytest.fixture
def fetch_http(monkeypatch):
    original = httpx.AsyncClient
    monkeypatch.setattr(deepseek_web, "get_api_key", lambda provider: "test-secret")
    monkeypatch.setattr(deepseek_web, "_NEXT_REQUEST", {})

    def install(handler):
        monkeypatch.setattr(
            deepseek_web.httpx,
            "AsyncClient",
            lambda **kw: original(**kw | {"transport": httpx.MockTransport(handler)}),
        )

    return install


async def test_a_long_page_is_read_on_and_its_source_recorded(fetch_http):
    fetch_http(
        lambda request: httpx.Response(
            200, json={"title": "Article", "content": "# Page\n" + "x" * 200}
        )
    )
    tool = WebFetchTool(ToolConfig(extra={"backend": "deepseek"}))
    call = {"url": "example.com", "max_length": 30}
    result = await tool.execute(call)
    assert result.success
    assert result.output.splitlines()[:2] == ["# Page", "x" * 23]
    further = int(re.search(r"offset=(\d+) goes on", result.output)[1])
    rest = await tool.execute({**call, "offset": further, "max_length": 1000})
    assert rest.output.splitlines()[0] == "x" * 177
    assert result.metadata["session_metadata"]["title"] == "Article"
    assert result.metadata["session_metadata"]["backend"] == "deepseek"
    assert result.metadata["url"] == "https://example.com"
    assert "test-secret" not in repr(result)


ARTICLE = "<p>" + "A long article about terrariums. " * 40 + "</p>"
APP = "<p>Loading</p><script>draw()</script>"
READER = "read by a third party " * 10


@pytest.mark.parametrize(
    "answer, shown, backend, text, browsers",
    [
        ({"html": ARTICLE + "<script>1</script>"}, None, "trafilatura", "article", 0),
        ({"html": "<p>Short, and done</p>"}, None, "trafilatura", "Short, and done", 0),
        ({"json": {"stars": 7}}, None, "httpx", '"stars"', 0),
        ({"html": APP}, "Drawn by its script", "browser", "Drawn by its script", 1),
        ({"html": APP}, None, "trafilatura", "Loading", 1),
        ({"status_code": 403}, "Shown to a browser", "browser", "Shown to", 1),
        ({"status_code": 403}, None, "jina", READER, 1),
        (
            {"content": b"%PDF", "headers": {"content-type": "application/pdf"}},
            None,
            "jina",
            READER,
            0,
        ),
    ],
)
async def test_a_page_is_read_by_the_first_way_that_shows_it(
    fetch_http, monkeypatch, answer, shown, backend, text, browsers
):
    """A page that a later way would show is not lost, and no browser starts in vain."""
    opened = []

    async def by_browser(url, context):
        opened.append(url)
        if shown is None:
            raise ways.NotReadError("there is no browser here")
        return page_text(f"<p>{shown}</p>", shown)

    def handle(request):
        if request.url.host == "r.jina.ai":
            return httpx.Response(200, text=READER)
        return httpx.Response(**{"status_code": 200, **answer})

    fetch_http(handle)
    monkeypatch.setattr(ways, "by_browser", by_browser)
    result = await WebFetchTool()._execute({"url": "https://example.com"})
    assert text in result.output
    assert result.metadata["requested_backend"] == "auto"
    assert result.metadata["backend"] == backend
    assert len(opened) == browsers


async def test_the_error_page_of_a_site_is_not_the_page(fetch_http):
    """The reader service gives the menus of a site around its "not found"."""
    menus = "[Home](https://example.com/home)\n" * 300

    def handle(request):
        if request.url.host != "r.jina.ai":
            return httpx.Response(404)
        head = "Title: Gone\n\nWarning: Target URL returned error 404: Not Found\n\n"
        return httpx.Response(200, text=head + menus)

    fetch_http(handle)
    result = await WebFetchTool()._execute({"url": "https://example.com/old"})
    assert not result.success and "404" in result.error
    assert len(result.error) < 600


async def test_a_page_that_no_way_reads_says_what_each_met(fetch_http):
    fetch_http(lambda request: httpx.Response(403))
    result = await WebFetchTool()._execute({"url": "https://example.com"})
    assert "403" in result.error and "no browser" in result.error


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:8000/x?key=secret",
        "http://127.0.0.1/x",
        "http://192.168.1.4/x",
        "http://[::1]/x",
        "http://nas.local/x",
        "http://wiki/x",
    ],
)
async def test_an_address_of_this_network_is_not_told_to_the_reader(fetch_http, url):
    asked = []

    def handle(request):
        asked.append(request.url.host)
        return httpx.Response(403)

    fetch_http(handle)
    result = await WebFetchTool()._execute({"url": url})
    assert not result.success and "r.jina.ai" not in asked


def test_a_page_is_read_as_a_browser_holds_it():
    """Links of tables without a body stay, words for browsers without scripts do not."""
    row = '<tr><td><a href="https://a.test/{0}">Story {0}</a></td><td>{0} points</td>'
    rows = "".join(row.format(number) + "</tr>" for number in range(30))
    html = f"<body><noscript>Turn on scripts</noscript><table>{rows}</table></body>"
    text = page_text(html).text
    assert "(https://a.test/7)" in text and "Turn on scripts" not in text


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
    monkeypatch.setattr(ways, "ask", unexpected)
    tool = WebFetchTool(ToolConfig(extra={"backend": "deepseek", "fallback": "auto"}))
    result = await tool._execute({"url": "https://example.com"})
    assert told_apart(result.error)[0].kind == kind
    assert len(calls) == 1


@pytest.mark.parametrize("fallback", ["none", "auto"])
async def test_transient_fallback_is_explicit(fetch_http, monkeypatch, fallback):
    fetch_http(lambda request: httpx.Response(503))
    monkeypatch.setattr(deepseek_web, "MAX_ATTEMPTS", 1)
    called = []

    async def ask(url):
        called.append(url)
        return ways.Answer("Recovered page", "text/plain")

    monkeypatch.setattr(ways, "ask", ask)
    result = await WebFetchTool(
        ToolConfig(extra={"backend": "deepseek", "fallback": fallback})
    )._execute({"url": "https://example.com"})
    if fallback == "none":
        assert told_apart(result.error)[0].kind == "away" and called == []
    else:
        assert result.output == "Recovered page"
        assert result.metadata["fallback_from"] == "deepseek"
        assert result.metadata["backend"] == "httpx"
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
    monkeypatch.setattr(ways, "ask", unexpected)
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
    """A site that redirects to a local port, read without a browser."""

    def handler(request):
        if request.url.host == "site.test":
            return httpx.Response(302, headers={"Location": "http://127.0.0.1:8001/x"})
        if request.url.host == "r.jina.ai":
            return httpx.Response(503)
        return httpx.Response(200, text="<p>local api</p>")

    original = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kw: original(**kw | {"transport": httpx.MockTransport(handler)}),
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
