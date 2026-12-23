from kohakuterrarium import Agent
from kohakuterrarium.modules.plugin import BasePlugin, PluginBlockError

class HandsOff(BasePlugin):
    name = "hands_off"

    async def pre_tool_execute(self, args, **call):
        if "orders" in str(args):
            raise PluginBlockError("Orders are for people only.")

clerk = await Agent.build("creatures/clerk", plugins=[HandsOff()])
await clerk.start()
result = await clerk.run("Clear the order list.")
print(result.text)
await clerk.stop()
