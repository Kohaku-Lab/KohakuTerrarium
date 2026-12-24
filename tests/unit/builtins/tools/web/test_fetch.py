"""Which backend ``web_fetch`` reads a page with, and when it takes the next one."""

import asyncio
import subprocess
import sys
from types import ModuleType

import httpx
import pytest

from kohakuterrarium.builtins.tools.web import missing
from kohakuterrarium.builtins.tools.web.fetch import WebFetchTool
from kohakuterrarium.modules.tool.base import ToolConfig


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
        return httpx.Response(200, text="<p>the page itself</p>")

    return reply


async def test_a_page_of_deepseek_is_cut_and_named(web):
    page = {"title": "Article", "content": "# Page\n" + "x" * 200}
    web.says(json=page)
    result = await _fetch({"url": "example.com", "max_length": 30}, backend="deepseek")
    assert web.bodies == [{"url": "https://example.com"}]
    assert len(result.output) == 30 and result.output.endswith("[truncated]")
    assert result.metadata["session_metadata"]["title"] == "Article"
    assert "test-secret" not in repr(result)


async def test_each_backend_is_tried_until_one_reads_the_page(web, monkeypatch):
    web.answer = _site(200)
    result = await _fetch()
    assert "the page itself" in result.output
    assert result.metadata["backend"] == "httpx"
    trafilatura = ModuleType("trafilatura")
    trafilatura.extract = lambda _html, **_kw: "the article"
    monkeypatch.setitem(sys.modules, "trafilatura", trafilatura)
    result = await _fetch()
    assert (result.output, result.metadata["backend"]) == ("the article", "trafilatura")


@pytest.mark.parametrize(
    ("status", "passes"),
    [(503, True), (400, False), (401, False), (402, False), (403, False), (404, False)],
)
async def test_a_failure_that_passes_may_fall_back(web, status, passes):
    web.answer = _site(status)
    assert str(status) in (await _fetch(backend="deepseek")).error
    assert web.asked == ["api.deepseek.com"]
    result = await _fetch(backend="deepseek", fallback="auto")
    if passes:
        assert "the page itself" in result.output
        assert result.metadata["fallback_from"] == "deepseek"
    else:
        assert str(status) in result.error and len(web.asked) == 2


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


def test_the_heavy_extractors_are_loaded_at_their_first_use():
    script = (
        "import sys, kohakuterrarium.builtins.tools.web.fetch\n"
        "print({'crawl4ai', 'trafilatura'} & set(sys.modules))"
    )
    done = subprocess.run(
        [sys.executable, "-c", script], check=True, capture_output=True, text=True
    )
    assert done.stdout.strip() == "set()"
