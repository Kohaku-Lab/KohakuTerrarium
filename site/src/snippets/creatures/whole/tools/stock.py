from kohakuterrarium.modules.tool.base import BaseTool, ToolResult

STOCK = {"fern": 3, "moss": 12}


class CheckStock(BaseTool):
    """Look up how many of a plant the shop has."""

    tool_name = "check_stock"
    description = "Look up how many of a plant the shop has. Use it when someone asks for a plant."

    async def _execute(self, args: dict, **kwargs) -> ToolResult:
        item = args["item"]
        return ToolResult(output=f"{item}: {STOCK.get(item, 0)}")
