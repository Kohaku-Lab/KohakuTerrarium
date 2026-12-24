"""Fetch web pages through progressively simpler Markdown extractors."""

import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from kohakuterrarium.builtins.tools.network import (
    HOP_HOOKS,
    HopRefused,
    active_policy,
    policy_of,
    refusal,
)
from kohakuterrarium.builtins.tools.web.deepseek import (
    DEEPSEEK_HOST,
    DeepSeekWebClient,
    DeepSeekWebError,
    DeepSeekWebTransientError,
    bounded_text,
    integer_argument,
    validate_url,
)
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.builtins.tools.web.missing import unusable
from kohakuterrarium.llm.recovery.service import service_refusal
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.logging import get_logger, log_dir
from kohakuterrarium.utils.refusal import Refusal

if TYPE_CHECKING:
    from kohakuterrarium.browser.proxy import FilteringProxy

html2text = deferred_module("html2text")
httpx = deferred_module("httpx")
filtering = deferred_module("kohakuterrarium.browser.proxy")
launch = deferred_module("kohakuterrarium.browser.launch")
BrowserPolicy = deferred("kohakuterrarium.browser.policy:NetworkPolicy")
blocked_hops = deferred("kohakuterrarium.browser.egress:blocked_hops")

logger = get_logger(__name__)

_ASK_THE_SITE = ("trafilatura", "httpx")
_BY_STATUS = {
    401: "blocked",
    403: "blocked",
    404: "gone",
    410: "gone",
    429: "busy",
    451: "blocked",
}
MAX_CONTENT_SIZE = 100_000  # Bound fetched pages before adding them to context.
FETCH_TIMEOUT = 30.0
USER_AGENT = "Mozilla/5.0 (compatible; KohakuTerrarium/1.0)"


@register_builtin("web_fetch")
class WebFetchTool(BaseTool):
    """Return a web page as bounded Markdown using the best available backend."""

    needs_context = True
    changes_nothing = True
    supports_background = True
    url_arguments = ("url",)

    @property
    def network_hosts(self) -> tuple[str, ...]:
        """The service the chosen backend asks to read the page."""
        return (DEEPSEEK_HOST,) if self.backend == "deepseek" else ()

    def __init__(self, config=None):
        super().__init__(config=config)
        self.refresh_runtime_options(dict(self.config.extra))

    def runtime_option_schema(self) -> dict[str, dict[str, Any]]:
        return {
            "backend": {
                "type": "enum",
                "values": ["auto", "deepseek"],
                "default": "auto",
                **unusable(deepseek=("deepseek",)),
                "doc": "auto uses the existing extractor chain; deepseek uses Fetch API.",
            },
            "fallback": {
                "type": "enum",
                "values": ["none", "auto"],
                "default": "none",
                "doc": "Use the extractor chain only after transient DeepSeek failures.",
            },
        }

    def refresh_runtime_options(self, options: dict[str, Any]) -> None:
        self.backend = str(options.get("backend", "auto"))
        self.fallback = str(options.get("fallback", "none"))

    @property
    def tool_name(self) -> str:
        return "web_fetch"

    @property
    def description(self) -> str:
        return (
            "Fetch one URL and return it as markdown. Use it to read a page, doc or "
            "API whose address you have. Not for finding pages - use web_search."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        with policy_of(kwargs.get("context")):
            return await self._fetch(args)

    async def _fetch(self, args: dict[str, Any]) -> ToolResult:
        url = args.get("url", "")
        if not isinstance(url, str) or not url.strip():
            return ToolResult(
                error="No URL provided. Usage: web_fetch(url='https://...')"
            )
        try:
            limit = integer_argument(
                args.get("max_length", MAX_CONTENT_SIZE), "max_length", MAX_CONTENT_SIZE
            )
        except DeepSeekWebError as exc:
            return ToolResult(error=str(exc))
        if "://" not in url:
            url = "https://" + url
        started = time.monotonic()
        selected, fallback = self.backend, self.fallback
        metadata = {"requested_backend": selected, "url": url}
        try:
            validate_url(url)
            if selected == "deepseek":
                try:
                    page = await DeepSeekWebClient().fetch(url)
                    result = ToolResult(output=page["content"], exit_code=0)
                    metadata.update(backend="deepseek", title=page["title"])
                except DeepSeekWebTransientError as exc:
                    if fallback != "auto":
                        raise
                    result = await self._fetch_auto(url)
                    metadata.update(fallback_from="deepseek", fallback_reason=str(exc))
            elif selected == "auto":
                result = await self._fetch_auto(url)
            else:
                return ToolResult(error=f"Unknown web fetch backend: {selected!r}")
        except DeepSeekWebError as exc:
            return ToolResult(error=str(exc))
        if not result.success:
            return result
        metadata.update(result.metadata)
        content = result.get_text_output()
        metadata.update(
            content_chars=len(content),
            truncated=len(content) > limit,
            duration_ms=round((time.monotonic() - started) * 1000, 1),
        )
        result.output = bounded_text(content, limit)
        result.metadata = {**metadata, "session_metadata": dict(metadata)}
        return result

    async def _fetch_auto(self, url: str) -> ToolResult:
        # What the site itself answered; the reader service speaks of itself.
        site_error: Exception | None = None
        for backend_name, backend_fn in [
            ("crawl4ai", _fetch_crawl4ai),
            ("trafilatura", _fetch_trafilatura),
            ("jina", _fetch_jina),
            ("httpx", _fetch_naive),
        ]:
            try:
                content = await backend_fn(url)
                if content and content.strip():
                    logger.info(
                        "Web fetch success",
                        url=url[:80],
                        backend=backend_name,
                        content_len=len(content),
                    )
                    return ToolResult(
                        output=content, exit_code=0, metadata={"backend": backend_name}
                    )
            except _SkipBackend:
                continue
            except HopRefused as exc:
                return ToolResult(error=f"SandboxViolation[network]: web_fetch: {exc}")
            except Exception as e:
                if backend_name in _ASK_THE_SITE:
                    site_error = e
                logger.debug(
                    "Web fetch backend failed, trying next",
                    backend=backend_name,
                    url=url[:80],
                    error=str(e),
                )
                continue

        refusal = _refusal_of(url, site_error)
        return ToolResult(error=f"{refusal.plain()}\nNot read: {url}")


def _refusal_of(url: str, error: Exception | None) -> Refusal:
    """What the site of ``url`` said no with; without an error it has no text."""
    host = urlsplit(url).netloc
    if error is None:
        return Refusal("empty", host)
    if isinstance(error, httpx.HTTPStatusError):
        status = error.response.status_code
        kind = _BY_STATUS.get(status, "away" if status >= 500 else "refused")
        return Refusal(kind, host, said=f"HTTP {status}")
    return service_refusal(error, host) or Refusal(
        "unreached", host, said=str(error) or type(error).__name__
    )


class _SkipBackend(Exception):
    """Signal that resolution should continue with the next backend."""


@asynccontextmanager
async def _policy_proxy() -> "AsyncIterator[FilteringProxy | None]":
    """The proxy a browser must use under a network policy; None without one."""
    policy = active_policy()
    if policy is None:
        yield None
        return
    proxy = filtering.FilteringProxy(
        BrowserPolicy(
            allow_loopback=True, allow_private=True, external_check=policy.check
        )
    )
    await proxy.start()
    try:
        yield proxy
    finally:
        await proxy.close()


def _refuse_blocked_page(proxy: "FilteringProxy", url: str, result: Any) -> None:
    """Refuse a page the proxy did not let through, or that led to such a page."""
    led_to = getattr(result, "redirected_url", None)
    for hop in blocked_hops(proxy.recent(), [url, led_to or url]):
        if reason := refusal(f"http://{_in_url(hop.host)}:{hop.port}/"):
            raise HopRefused(reason)
        raise _SkipBackend


def _in_url(host: str) -> str:
    return f"[{host}]" if ":" in host else host


async def _fetch_crawl4ai(url: str) -> str:
    """Render with Crawl4AI and prefer trafilatura extraction."""
    try:
        from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
        from crawl4ai.async_logger import AsyncFileLogger
    except ImportError:
        raise _SkipBackend from None

    run_cfg = CrawlerRunConfig(verbose=False, log_console=False)
    crawl4ai_logger = AsyncFileLogger(str(log_dir() / "crawl4ai.log"))

    async with _policy_proxy() as proxy:
        browser_cfg = BrowserConfig(
            headless=True,
            verbose=False,
            proxy_config={"server": proxy.url} if proxy else None,
            extra_args=list(launch.NETWORK_ARGS) if proxy else None,
        )
        async with AsyncWebCrawler(
            config=browser_cfg, logger=crawl4ai_logger
        ) as crawler:
            result = await crawler.arun(url=url, config=run_cfg)
        if proxy:
            _refuse_blocked_page(proxy, url, result)
        if not result.success:
            raise _SkipBackend

        if result.html:
            try:
                import trafilatura
            except ImportError:
                trafilatura = None
            if trafilatura is not None:
                content = trafilatura.extract(
                    result.html,
                    output_format="markdown",
                    include_links=True,
                    include_images=False,
                    include_tables=True,
                )
                if content and content.strip():
                    return content

        md = result.markdown
        text = str(md) if md else ""
        if not text.strip():
            raise _SkipBackend
        return text


async def _fetch_trafilatura(url: str) -> str:
    """Fetch static HTML and extract its main content with trafilatura."""
    try:
        import trafilatura
    except ImportError:
        raise _SkipBackend from None

    async with httpx.AsyncClient(
        timeout=FETCH_TIMEOUT,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
        event_hooks=HOP_HOOKS,
    ) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        html = resp.text

    content = trafilatura.extract(
        html,
        output_format="markdown",
        include_links=True,
        include_images=False,
        include_tables=True,
    )
    if not content:
        raise _SkipBackend
    return content


async def _fetch_jina(url: str) -> str:
    """Fetch Markdown through the Jina Reader API, where the policy allows it."""
    jina_url = f"https://r.jina.ai/{url}"
    async with httpx.AsyncClient(
        timeout=FETCH_TIMEOUT,
        follow_redirects=True,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/markdown",
        },
        event_hooks=HOP_HOOKS,
    ) as client:
        try:
            resp = await client.get(jina_url)
        except HopRefused as exc:
            logger.debug("Jina Reader refused by the network policy", reason=str(exc))
            raise _SkipBackend from None
        resp.raise_for_status()
        content = resp.text

    if not content or len(content.strip()) < 50:
        raise _SkipBackend
    return content


async def _fetch_naive(url: str) -> str:
    """Fetch HTML directly and convert it with basic structural stripping."""
    async with httpx.AsyncClient(
        timeout=FETCH_TIMEOUT,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
        event_hooks=HOP_HOOKS,
    ) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        html = resp.text

    h = html2text.HTML2Text()
    h.ignore_links = False
    h.ignore_images = True
    h.body_width = 0  # Preserve source line structure for model readability.
    return h.handle(html)
