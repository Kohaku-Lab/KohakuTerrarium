"""Fetch one web page as bounded Markdown."""

import time
from collections.abc import Awaitable
from typing import Any
from urllib.parse import unquote, urlsplit

from kohakuterrarium.builtins.tools.arguments import ArgumentError, bool_arg
from kohakuterrarium.builtins.tools.files.pdf import read_pdf
from kohakuterrarium.builtins.tools.network import HopRefused, policy_of
from kohakuterrarium.builtins.tools.web.deepseek import (
    DEEPSEEK_HOST,
    DeepSeekWebClient,
    DeepSeekWebError,
    DeepSeekWebTransientError,
    integer_argument,
    validate_url,
)
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.builtins.tools.web.missing import unusable
from kohakuterrarium.builtins.tools.web.page import ways
from kohakuterrarium.builtins.tools.web.page.markdown import (
    PageText,
    page_text,
    whole_page,
)
from kohakuterrarium.core.tools.output_size import beginning
from kohakuterrarium.llm.recovery.service import service_refusal
from kohakuterrarium.utils.policies import host_switched_at
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.refusal import Refusal

agent_sees = deferred("kohakuterrarium.core.given.unseen:agent_sees")
httpx = deferred_module("httpx")

logger = get_logger(__name__)

# What the status of a site's answer says of the page.
_BY_STATUS = {
    401: "blocked",
    403: "blocked",
    404: "gone",
    410: "gone",
    429: "busy",
    451: "blocked",
}
MAX_CONTENT_SIZE = 100_000  # Bound fetched pages before adding them to context.
# Of the answer, room for the remark on how to go on.
_REMARK_BYTES = 200


@register_builtin("web_fetch")
class WebFetchTool(BaseTool):
    """Return a web page as bounded Markdown using the best available backend."""

    works = "here"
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
                "doc": "auto reads the page itself, in a browser when that shows too little; deepseek uses Fetch API.",
            },
            "fallback": {
                "type": "enum",
                "values": ["none", "auto"],
                "default": "none",
                "doc": "Read the page itself only after transient DeepSeek failures.",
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
            "Fetch one URL and return it as markdown. Use it to read a page, PDF or "
            "API whose address you have. Not for finding pages - use web_search."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        context = kwargs.get("context")
        with policy_of(context):
            return await self._fetch(args, context)

    async def _fetch(self, args: dict[str, Any], context: Any) -> ToolResult:
        url = args.get("url", "")
        if not isinstance(url, str) or not url.strip():
            return ToolResult(
                error="No URL provided. Usage: web_fetch(url='https://...')"
            )
        try:
            limit = integer_argument(
                args.get("max_length", MAX_CONTENT_SIZE), "max_length", MAX_CONTENT_SIZE
            )
            offset = args.get("offset") or 0
            if str(offset) != "0":
                offset = integer_argument(offset, "offset")
            offset = int(offset)
            wants_links = bool_arg(args, "links")
        except (ArgumentError, DeepSeekWebError) as exc:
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
                    result = await self._fetch_auto(url, context, offset)
                    metadata.update(fallback_from="deepseek", fallback_reason=str(exc))
            elif selected == "auto":
                result = await self._fetch_auto(url, context, offset)
            else:
                return ToolResult(error=f"Unknown web fetch backend: {selected!r}")
        except DeepSeekWebError as exc:
            return ToolResult(error=str(exc))
        if not result.success:
            return result
        links = result.metadata.pop("links", ())
        metadata.update(result.metadata)
        if metadata.get("backend") == "pdf":
            result.metadata = {**metadata, "session_metadata": {"url": url}}
            return result
        content = result.get_text_output()
        if wants_links and links:
            content = "\n".join([content, "", "More links of the page:", *links])
        metadata.update(
            content_chars=len(content),
            duration_ms=round((time.monotonic() - started) * 1000, 1),
        )
        part, end = _part_of(content, offset, limit, self.output_limit)
        if links and not wants_links and end == len(content):
            part += f"\n[{len(links)} more links of the page: links=true lists them.]"
        result.output = part
        metadata["truncated"] = end < len(content)
        result.metadata = {**metadata, "session_metadata": dict(metadata)}
        return result

    async def _pdf(self, answer: ways.Answer, page: int, context: Any) -> ToolResult:
        """The pages of a PDF from ``page`` on, as ``read`` gives them."""
        agent = context.agent if context and not context.subagent else None
        name = unquote(urlsplit(answer.url).path.rpartition("/")[2]) or "document.pdf"
        result = await read_pdf(
            answer.data,
            answer.url,
            name,
            first=page,
            count=0,
            room=self.output_limit,
            sees=agent is None or agent_sees(agent),
            options=self.config.extra,
            begins=True,
        )
        result.metadata["backend"] = "pdf"
        return result

    async def _fetch_auto(self, url: str, context: Any, offset: int) -> ToolResult:
        """The page itself first; a browser when it shows too little; then the reader.

        ``offset`` is the first page to read of a PDF.
        """
        reading = _Reading(url)
        try:
            answer = await reading.attempt("httpx", ways.ask(url, context))
            if answer is not None and answer.is_pdf:
                pdf = await reading.attempt("pdf", self._pdf(answer, offset, context))
                if pdf is not None:
                    return pdf
            elif answer is not None and answer.is_text and not answer.is_html:
                return reading.done("httpx", answer.text)
            plain = PageText("", thin=True)
            if answer is not None and answer.is_html:
                plain = page_text(answer.text, url=answer.url)
            if plain.text and not plain.thin:
                return reading.done("trafilatura", plain.text, plain.links)
            if answer is None or answer.is_html:
                shown = await reading.attempt("browser", ways.by_browser(url, context))
                if shown is not None and len(shown.text) > len(plain.text):
                    return reading.done("browser", shown.text, shown.links)
        except HopRefused as exc:
            refused = f"SandboxViolation[network]: web_fetch: {exc}"
            return ToolResult(error=refused + host_switched_at(refused))
        if plain.text:
            return reading.done("trafilatura", plain.text, plain.links)
        if read := await reading.attempt("jina", ways.by_reader(url)):
            return reading.done("jina", read)
        if answer is not None and answer.is_html:
            if text := whole_page(answer.text, answer.url):
                return reading.done("httpx", text)
        return ToolResult(error=reading.why())


def _part_of(page: str, offset: int, limit: int, most: int) -> tuple[str, int]:
    """``limit`` characters of ``page`` from ``offset`` on, and where they end.

    ``most`` is what the answer may hold; 0 for any size.
    """
    if offset and offset >= len(page):
        none = f"[The page has {len(page)} characters, none from offset {offset} on.]"
        return none, len(page)
    part = page[offset : offset + limit]
    if most:
        part = beginning(part, most - min(_REMARK_BYTES, most // 4), most)
    end = offset + len(part)
    if end < len(page):
        part += f"\n[Characters {offset}-{end} of {len(page)}; offset={end} goes on.]"
    return part, end


class _Reading:
    """The attempts to read one page, and why each of them did not work."""

    def __init__(self, url: str) -> None:
        self._url = url
        self._failed: list[str] = []
        # The error of asking the site itself; the reader service speaks of itself.
        self._of_site: Exception | None = None

    async def attempt(self, way: str, reading: Awaitable[Any]) -> Any:
        """What ``reading`` gives; ``None``, noted, when it does not work."""
        try:
            return await reading
        except HopRefused:
            raise
        except Exception as exc:
            reason = str(exc).partition("\n")[0] or type(exc).__name__
            if way == "httpx":
                self._of_site = exc
            else:
                self._failed.append(f"{way}: {reason}")
            logger.debug(
                "Web fetch backend failed, trying next",
                backend=way,
                url=self._url[:80],
                error=str(exc),
            )
            return None

    def done(self, way: str, text: str, links: tuple[str, ...] = ()) -> ToolResult:
        """``text``, and in the metadata the ``links`` of the page it does not have."""
        logger.info(
            "Web fetch success",
            url=self._url[:80],
            backend=way,
            content_len=len(text),
        )
        about = {"backend": way, "links": links}
        return ToolResult(output=text, exit_code=0, metadata=about)

    def why(self) -> str:
        """What the site said no with, then what each way met."""
        refusal = _refusal_of(self._url, self._of_site)
        met = "; ".join(self._failed) or (
            "" if self._of_site is not None else "It holds no text."
        )
        return f"{refusal.plain()}\nNot read: {self._url}. {met}".rstrip()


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


__all__ = ["MAX_CONTENT_SIZE", "WebFetchTool"]
