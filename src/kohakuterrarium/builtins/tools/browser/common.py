"""Shared base of the browser tools: session lookup, argument reading, result shaping.

Every tool reaches its ``BrowserSession`` through ``browser.access`` (the
``browser`` plugin publishes it) and turns the session's ``BrowserResult`` or
raised ``BrowserError`` into a ``ToolResult``.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.browser.access import browser_access
from kohakuterrarium.browser.actions.parse import is_neutral
from kohakuterrarium.browser.errors import BrowserError
from kohakuterrarium.builtins.tools.arguments import (
    ArgumentError,
    bool_arg,
    int_arg,
    text_arg,
)
from kohakuterrarium.builtins.tools.waiting import tell_waiting
from kohakuterrarium.errors import KTError
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
    resolve_tool_path,
)
from kohakuterrarium.screen.control import USER_HOLDS, waits_told
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.scope import Access
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.browser.session.types import BrowserResult

wrap_untrusted = deferred("kohakuterrarium.browser.page.results:wrap_untrusted")

logger = get_logger(__name__)

ERROR_ORIGIN = "browser error detail"
TAB_ARG = "tab"
BODY_ARG = "content"
NO_PLUGIN = (
    "the browser tools need the browser plugin, which is not loaded for this "
    "creature; enable the plugin named 'browser'"
)
FAILED = "the browser call did not succeed; the result below says why"


def files_list(value: Any) -> list[str]:
    """Paths from a list, a JSON list string, or one path per line."""
    if value is None or value == "":
        return []
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("["):
            try:
                value = json.loads(text)
            except ValueError:
                raise ArgumentError(
                    'files must be a list of paths, e.g. ["report.pdf"]'
                ) from None
        else:
            value = [line.strip() for line in text.splitlines() if line.strip()]
    if not isinstance(value, (list, tuple)) or not all(
        isinstance(item, str) and item.strip() for item in value
    ):
        raise ArgumentError("files must be a list of non-empty path strings")
    return [item.strip() for item in value]


def guarded_path(
    raw: str, context: ToolContext | None, name: str, access: Access = "read"
) -> Path:
    """``raw`` resolved against the working directory and passed through the path guard."""
    path = resolve_tool_path(raw, context)
    guard = getattr(context, "path_guard", None)
    message = guard.check(str(path), access) if guard is not None else None
    if message:
        raise ArgumentError(f"{name}: {message}")
    return path


class BrowserTool(BaseTool):
    """One browser tool: validate arguments, call the session, shape the result.

    Subclasses set ``arguments`` (accepted names besides ``content``) and
    ``neutral`` (each optional argument's "not given" value, which is dropped
    before ``parse``), and implement ``parse`` (arguments to call keywords)
    and ``run`` (the session call). ``failure`` is the error line shown above
    an ``is_error`` result.
    """

    works = "off"
    needs_context = True
    is_concurrency_safe = False
    network_access = True
    runs_in_folder = False
    allowed_as = "browser_*"
    arguments: tuple[str, ...] = ()
    neutral: dict[str, Any] = {}
    failure: str = FAILED

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def parse(self, args: dict[str, Any], context: ToolContext | None) -> dict:
        """The validated keywords for ``run``; raises ``ArgumentError``."""
        raise NotImplementedError

    async def run(self, session: Any, call: dict, context: ToolContext | None) -> Any:
        """Call the session and return its ``BrowserResult`` or a finished ``ToolResult``."""
        raise NotImplementedError

    def explained(self, args: dict[str, Any], context: Any) -> dict[str, Any]:
        """The refs of controls with the names the page gives them."""
        session = getattr(browser_access(context), "session", None)
        if session is None:
            return args
        tab = args.get(TAB_ARG) or None
        return _with_names(args, lambda ref: session.name_of(ref, tab))

    def call_for(self, args: dict[str, Any], context: ToolContext | None) -> dict:
        """Check names, drop neutral values and parse ``args`` into the keywords for ``run``."""
        self.check_names(args)
        given = {
            key: value
            for key, value in args.items()
            if key not in self.neutral or not is_neutral(value, self.neutral[key])
        }
        return self.parse(given, context)

    def check_names(self, args: dict[str, Any]) -> None:
        """Reject argument names this tool does not take, naming the ones it does."""
        allowed = set(self.arguments) | {BODY_ARG}
        unknown = sorted(k for k in args if k not in allowed and not k.startswith("_"))
        if unknown:
            raise ArgumentError(
                f"unknown argument {unknown[0]!r}; this tool takes "
                + ", ".join(self.arguments)
            )

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None, **kwargs: Any
    ) -> ToolResult:
        service = browser_access(context)
        if service is None:
            return ToolResult(error=NO_PLUGIN)
        session = None
        try:
            call = self.call_for(args, context)
            waits_told.set(
                lambda waits: tell_waiting(
                    self.tool_name, context, USER_HOLDS if waits else ""
                )
            )
            session = await service.prepare(context)
            result = await self.run(session, call, context)
        except ArgumentError as exc:
            return ToolResult(error=f"{self.tool_name}: {exc}")
        except BrowserError as exc:
            return self.error_result(exc, session or getattr(service, "session", None))
        except KTError as exc:
            return ToolResult(error=f"{self.tool_name}: {exc}")
        except Exception as exc:
            logger.warning(
                "Browser tool failed unexpectedly",
                tool_name=self.tool_name,
                error_type=type(exc).__name__,
            )
            return ToolResult(
                error=(
                    f"{self.tool_name} failed unexpectedly ({type(exc).__name__}); "
                    "take a snapshot to see the browser's state"
                )
            )
        if isinstance(result, ToolResult):
            return result
        return self.to_result(result)

    def error_result(self, exc: BrowserError, session: Any) -> ToolResult:
        """A raised session error: its safe message, its page-derived detail wrapped."""
        text = f"{self.tool_name}: {exc}"
        token = getattr(session, "token", None)
        if exc.detail and token:
            text += "\n" + wrap_untrusted(exc.detail, ERROR_ORIGIN, token)
        meta = {"tool": self.tool_name, "ok": False, "error": type(exc).__name__}
        return ToolResult(error=text, metadata=session_metadata(meta))

    def to_result(self, result: "BrowserResult") -> ToolResult:
        """A session result as text output; ``is_error`` adds the failure line."""
        meta = {"tool": self.tool_name, "ok": not result.is_error, **result.meta}
        if result.is_error:
            return ToolResult(
                output=result.text, error=self.failure, metadata=session_metadata(meta)
            )
        return ToolResult(
            output=result.text, exit_code=0, metadata=session_metadata(meta)
        )


def _with_names(value: Any, name_of: Callable[[str], str]) -> Any:
    """``value`` with the name of its control behind each ``ref`` within it."""
    if isinstance(value, list):
        return [_with_names(one, name_of) for one in value]
    if not isinstance(value, dict):
        return value
    named = {key: _with_names(one, name_of) for key, one in value.items()}
    ref = value.get("ref")
    name = name_of(ref) if isinstance(ref, str) and ref else ""
    return {**named, "ref": f"{ref} “{name}”"} if name else named


def session_metadata(meta: dict[str, Any]) -> dict[str, Any]:
    """The ``ToolResult.metadata`` envelope that carries ``meta`` to every surface."""
    return {"session_metadata": {"browser": meta}}


def tab_schema() -> dict[str, str]:
    """The ``tab`` property every browser tool's schema shares."""
    return {"type": "string", "description": 'Tab id; "" = active tab'}


def tab_arg(args: dict[str, Any]) -> str | None:
    """The ``tab`` argument: a tab id such as ``t2``, or ``None`` for the active tab."""
    return text_arg(args, TAB_ARG)


__all__ = [
    "ArgumentError",
    "BODY_ARG",
    "BrowserTool",
    "ERROR_ORIGIN",
    "NO_PLUGIN",
    "TAB_ARG",
    "bool_arg",
    "files_list",
    "guarded_path",
    "int_arg",
    "session_metadata",
    "tab_arg",
    "tab_schema",
    "text_arg",
]
