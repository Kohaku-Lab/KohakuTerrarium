"""Which backend ``web_fetch`` reads a page with, and when it takes the next one."""

import asyncio
import re
import subprocess
import sys

import httpx
import pymupdf
import pytest

from kohakuterrarium.builtins.tools.web import missing
from kohakuterrarium.builtins.tools.web.fetch import WebFetchTool
from kohakuterrarium.builtins.tools.web.page import ways
from kohakuterrarium.builtins.tools.web.page.markdown import page_text
from kohakuterrarium.modules.tool.base import ToolConfig
from kohakuterrarium.utils.refusal import told_apart


async def _fetch(args=None, **options):
    tool = WebFetchTool(ToolConfig(extra=options))
    return await tool.execute({"url": "https://example.com", **(args or {})})


def _site(deepseek_status):
    """DeepSeek answers ``deepseek_status``; the page itself can be read."""

    def reply(request):
        if request.url.host == "api.deepseek.com":
            return httpx.Response(deepseek_status)
        if request.url.host == "r.jina.ai":
            return httpx.Response(503)
        return httpx.Response(200, html="<p>the page itself</p>")

    return reply


async def test_a_long_page_is_read_on_and_its_source_recorded(web):
    web.says(json={"title": "Article", "content": "# Page\n" + "x" * 200})
    call = {"url": "example.com", "max_length": 30}
    result = await _fetch(call, backend="deepseek")
    assert web.bodies == [{"url": "https://example.com"}]
    assert result.output.splitlines()[:2] == ["# Page", "x" * 23]
    further = int(re.search(r"offset=(\d+) goes on", result.output)[1])
    more = {**call, "offset": further, "max_length": 1000}
    rest = await _fetch(more, backend="deepseek")
    assert rest.output.splitlines()[0] == "x" * 177
    assert result.metadata["session_metadata"]["title"] == "Article"
    assert "test-secret" not in repr(result)


ARTICLE = "<p>" + "A long article about terrariums. " * 40 + "</p>"
APP = "<p>Loading</p><script>draw()</script>"
READER = "read by a third party " * 10
PDF = {"content": b"%PDF", "headers": {"content-type": "application/pdf"}}


@pytest.mark.parametrize(
    ("answer", "shown", "backend", "text", "browsers"),
    [
        ({"html": ARTICLE + "<script>1</script>"}, None, "trafilatura", "article", 0),
        ({"html": "<p>Short, and done</p>"}, None, "trafilatura", "Short, and done", 0),
        ({"json": {"stars": 7}}, None, "httpx", '"stars"', 0),
        ({"html": APP}, "Drawn by its script", "browser", "Drawn by its script", 1),
        ({"html": APP}, None, "trafilatura", "Loading", 1),
        ({"status_code": 403}, "Shown to a browser", "browser", "Shown to", 1),
        ({"status_code": 403}, None, "jina", READER, 1),
        (PDF, None, "jina", READER, 0),
    ],
)
async def test_a_page_is_read_by_the_first_way_that_shows_it(
    web, monkeypatch, answer, shown, backend, text, browsers
):
    """A page that a later way would show is not lost, and no browser starts in vain."""
    opened = []

    async def by_browser(url, context):
        opened.append(url)
        if shown is None:
            raise ways.NotReadError("there is no browser here")
        return page_text(f"<p>{shown}</p>", shown)

    def reply(request):
        if request.url.host == "r.jina.ai":
            return httpx.Response(200, text=READER)
        return httpx.Response(**{"status_code": 200, **answer})

    web.answer = reply
    monkeypatch.setattr(ways, "by_browser", by_browser)
    result = await _fetch()
    assert text in result.output and len(opened) == browsers
    assert result.metadata["requested_backend"] == "auto"
    assert result.metadata["backend"] == backend


RULES = """<html><head><title>Rules</title></head><body>
<p><a href="/">Home</a> <a href="#top">Up</a></p>
<table><tr><th>Name</th><th>Year</th></tr>
<tr><td><a href="r-112.html">Travel rules</a></td><td>112</td></tr>
<tr><td><a href="r-115.html">Travel rules</a></td><td>115</td></tr></table>
</body></html>"""
MENU = '<nav><a href="/files/notes.pdf">Notes</a></nav><article>%s</article>' % ARTICLE


async def test_the_links_of_a_page_can_be_followed(web):
    """Two rules of one name are told apart, and a file beside the text is found."""
    url = "https://example.com/office/rules.html"
    web.says(html=RULES)
    rules = (await _fetch({"url": url})).output
    for year in (112, 115):
        assert f"[Travel rules](https://example.com/office/r-{year}.html)" in rules
    assert "#top" not in rules
    web.says(html=MENU)
    assert "notes.pdf" not in (short := (await _fetch({"url": url})).output)
    assert "1 more links" in short
    listed = (await _fetch({"url": url, "links": True})).output
    assert "[Notes](https://example.com/files/notes.pdf)" in listed


async def test_a_pdf_is_read_page_by_page(web):
    """The pages come as text and picture, and a long one goes on where it was cut."""
    doc = pymupdf.open()
    for number in range(1, 23):
        doc.new_page(width=200, height=100).insert_text((20, 50), f"Clause {number}.")
    # Servers that name no kind send it too.
    kind = {"content-type": "application/octet-stream"}
    web.says(content=doc.tobytes(), headers=kind)
    first = await _fetch({"url": "https://example.com/rules.pdf"})
    text = first.get_text_output()
    assert "Clause 1." in text and "Clause 21." not in text and first.has_images()
    further = int(re.search(r"offset=(\d+) goes on", text)[1])
    rest = await _fetch({"url": "https://example.com/rules.pdf", "offset": further})
    assert f"Clause {further}." in rest.get_text_output()
    assert "Clause 22." in rest.get_text_output()


async def test_the_error_page_of_a_site_is_not_the_page(web):
    """The reader service gives the menus of a site around its "not found"."""
    head = "Title: Gone\n\nWarning: Target URL returned error 404: Not Found\n\n"
    menus = "[Home](https://example.com/home)\n" * 300

    def reply(request):
        if request.url.host != "r.jina.ai":
            return httpx.Response(404)
        return httpx.Response(200, text=head + menus)

    web.answer = reply
    result = await _fetch()
    assert not result.success and "404" in result.error and len(result.error) < 600
    web.says(403)
    refused = await _fetch()
    assert "403" in refused.error and "no browser" in refused.error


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
async def test_an_address_of_this_network_is_not_told_to_the_reader(web, url):
    asked = []

    def handle(request):
        asked.append(request.url.host)
        return httpx.Response(403)

    web.answer = handle
    result = await _fetch({"url": url})
    assert not result.success and "r.jina.ai" not in asked


def test_a_page_is_read_as_a_browser_holds_it():
    """Links of tables without a body stay, words for browsers without scripts do not."""
    row = '<tr><td><a href="https://a.test/{0}">Story {0}</a></td><td>{0} points</td>'
    rows = "".join(row.format(number) + "</tr>" for number in range(30))
    html = f"<body><noscript>Turn on scripts</noscript><table>{rows}</table></body>"
    text = page_text(html).text
    assert "(https://a.test/7)" in text and "Turn on scripts" not in text


@pytest.mark.parametrize(
    ("status", "kind", "passes"),
    [
        (503, "away", True),
        (400, "refused", False),
        (401, "key", False),
        (402, "credit", False),
        (403, "refused", False),
        (404, "empty", False),
    ],
)
async def test_a_failure_that_passes_may_fall_back(web, status, kind, passes):
    web.answer = _site(status)
    alone = await _fetch(backend="deepseek")
    assert told_apart(alone.error)[0].kind == kind
    assert web.asked == ["api.deepseek.com"]
    result = await _fetch(backend="deepseek", fallback="auto")
    if passes:
        assert "the page itself" in result.output
        assert result.metadata["fallback_from"] == "deepseek"
    else:
        assert told_apart(result.error)[0].kind == kind and len(web.asked) == 2


async def test_a_cancelled_fetch_does_not_fall_back(web):
    started = asyncio.Event()

    async def reply(_request):
        started.set()
        await asyncio.Event().wait()

    web.answer = reply
    task = asyncio.create_task(_fetch(backend="deepseek", fallback="auto"))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert web.asked == ["api.deepseek.com"]


@pytest.mark.parametrize(
    "args",
    [
        {"url": ""},
        {"url": 1},
        {"url": "ftp://example.com"},
        {"url": "https://user:pass@example.com"},
        {"max_length": 0},
        {"max_length": True},
        {"max_length": 100001},
    ],
)
async def test_arguments_that_make_no_sense_are_not_sent(web, args):
    assert (await _fetch(args)).error and web.asked == []


def test_deepseek_is_offered_with_a_key_only(monkeypatch):
    monkeypatch.setattr(missing, "has_api_key", lambda _provider: False)
    with pytest.raises(ValueError, match="key is not configured"):
        WebFetchTool().validate_runtime_options({"backend": "deepseek"})


def test_what_reads_a_page_is_loaded_at_its_first_use():
    script = (
        "import sys, kohakuterrarium.builtins.tools.web.fetch\n"
        "heavy = {'trafilatura', 'lxml', 'playwright'}\n"
        "print((heavy | {'kohakuterrarium.browser.program.here'}) & set(sys.modules))"
    )
    done = subprocess.run(
        [sys.executable, "-c", script], check=True, capture_output=True, text=True
    )
    assert done.stdout.strip() == "set()"
