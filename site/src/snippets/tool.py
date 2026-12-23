import kohakuterrarium as kt

STOCK = {"fern": 3, "moss": 12}

@kt.tool
def check_stock(item: str) -> str:
    """How many of a plant we have."""
    return f"{item}: {STOCK.get(item, 0)}"

clerk = await kt.Agent.build("creatures/clerk", tools=[check_stock])
await clerk.start()
result = await clerk.run("Can I sell five ferns?")
print(result.text)
await clerk.stop()
