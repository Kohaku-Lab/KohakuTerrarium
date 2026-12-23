from mcp.server.fastmcp import FastMCP

server = FastMCP("stock")


@server.tool()
def count(item: str) -> int:
    """How many of a plant are on the shelf."""
    return {"fern": 3, "moss": 12}.get(item, 0)


server.run()
