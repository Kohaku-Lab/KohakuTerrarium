"""``computer_look``: the screen as a picture, and its words on request."""

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.tools.arguments import bool_arg, text_arg
from kohakuterrarium.builtins.tools.computer.common import ComputerTool
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.modules.tool.base import ToolResult

if TYPE_CHECKING:
    from kohakuterrarium.computer.session import ComputerSession


@register_builtin("computer_look")
class ComputerLookTool(ComputerTool):
    """See the whole screen, one window, or a region enlarged."""

    changes_nothing = True
    arguments = ("region", "window", "text")

    @property
    def tool_name(self) -> str:
        return "computer_look"

    @property
    def description(self) -> str:
        return (
            "See the screen of your computer. Use it to start, or to look closer at "
            "a window or region."
        )

    def properties(self) -> dict[str, Any]:
        return {
            "region": {
                "type": "array",
                "items": {"type": "integer"},
                "description": "[x, y, width, height], shown enlarged; [] = all",
            },
            "window": {
                "type": "string",
                "description": 'Only the window with this in its title; "" = all',
            },
            "text": {
                "type": "boolean",
                "description": "Also read the words, with their points",
            },
        }

    async def work(
        self,
        session: "ComputerSession",
        args: dict[str, Any],
        sees: bool,
        on_wait: Callable[[bool], None],
    ) -> ToolResult:
        look = await session.look(
            region=args.get("region"),
            window=text_arg(args, "window") or "",
            words=bool_arg(args, "text") or not sees,
            on_wait=on_wait,
        )
        return await self.answer([], look, sees)
