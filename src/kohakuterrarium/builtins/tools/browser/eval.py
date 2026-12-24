"""``browser_eval``: run JavaScript in the page and return its JSON result."""

import asyncio
from dataclasses import replace
from pathlib import Path
from typing import Any

from kohakuterrarium.browser.session.types import EVAL_MAX_CHARS
from kohakuterrarium.builtins.tools.browser.common import (
    BODY_ARG,
    TAB_ARG,
    ArgumentError,
    BrowserTool,
    guarded_path,
    tab_arg,
    tab_schema,
    text_arg,
)
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.modules.tool.base import ToolContext

PATH_ARG = "path"
# So much of a result that is written to a file is shown.
SAVED_SHOWN = 500


@register_builtin("browser_eval")
class BrowserEvalTool(BrowserTool):
    """Evaluate an expression or function in the page; with ``ref`` it receives the element."""

    path_arguments = {PATH_ARG: "write"}
    arguments = ("expression", "ref", PATH_ARG, TAB_ARG)
    neutral = {"ref": "", PATH_ARG: "", TAB_ARG: ""}
    failure = "it did not succeed; the result below says why"

    @property
    def tool_name(self) -> str:
        return "browser_eval"

    @property
    def description(self) -> str:
        return (
            "Run JavaScript in the browser page and return JSON. Use it to read "
            "state the snapshot does not show."
        )

    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "JavaScript expression or function",
                },
                "ref": {
                    "type": "string",
                    "description": 'Element passed to the function; "" = none',
                },
                PATH_ARG: {
                    "type": "string",
                    "description": 'Write the whole result to this file; "" = don\'t',
                },
                TAB_ARG: tab_schema(),
            },
            "required": ["expression"],
        }

    def parse(self, args: dict[str, Any], context: ToolContext | None) -> dict:
        expression = args.get("expression")
        if expression is None or expression == "":
            expression = args.get(BODY_ARG)
        if not isinstance(expression, str) or not expression.strip():
            raise ArgumentError(
                "expression is required: a JavaScript expression or function"
            )
        raw = text_arg(args, PATH_ARG)
        return {
            "expression": expression,
            "ref": text_arg(args, "ref"),
            "path": guarded_path(raw, context, PATH_ARG, "write") if raw else None,
            "tab_id": tab_arg(args),
        }

    async def run(self, session: Any, call: dict, context: ToolContext | None) -> Any:
        path: Path | None = call["path"]
        result = await session.evaluate(
            call["expression"],
            ref=call["ref"],
            max_chars=SAVED_SHOWN if path else EVAL_MAX_CHARS,
            tab_id=call["tab_id"],
        )
        if path is None or result.whole is None:
            return result
        try:
            await asyncio.to_thread(_write, path, result.whole)
        except OSError as exc:
            line = f"Not saved to {path} ({type(exc).__name__})."
            return replace(result, text=f"{result.text}\n{line}", is_error=True)
        line = f"Saved to {path} ({len(result.whole)} characters)."
        return replace(result, text=f"{result.text}\n{line}")


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")
