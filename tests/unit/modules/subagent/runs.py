"""Sub-agents of a manager without a creature, for the tests of this folder."""

import asyncio
from typing import Any

from kohakuterrarium import tool as kt_tool
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.subagent.manager import SubAgentManager
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry


def plugins_of(*plugins: Any) -> PluginManager:
    manager = PluginManager()
    for plugin in plugins:
        manager.register(plugin)
    return manager


def manager_of(llm: Any, *tools: Any, plugins=(), fmt="native", **config: Any):
    """A manager with the sub-agent ``worker``, which has all ``tools``."""
    registry = Registry()
    for one in tools:
        registry.register_tool(one)
    manager = SubAgentManager(
        registry,
        llm,
        tool_format=fmt,
        init_plugins=lambda *_, **__: plugins_of(*plugins),
    )
    names = config.pop("tools", registry.list_tools())
    manager.register(SubAgentConfig(name="worker", tools=names, **config))
    return manager


async def run_of(manager: SubAgentManager, task: str = "the task"):
    """The result of one run and its messages."""
    job = await manager.spawn("worker", task)
    result = await manager.wait_for(job, timeout=20)
    return result, manager.get_subagent_conversation(job)


def calling(fmt: str, *calls: tuple[str, dict], text: str = "") -> Any:
    """One answer of the model that makes ``calls`` in the format ``fmt``."""
    if fmt == "native":
        return ScriptEntry(text, calls=list(calls))
    blocks = (
        f"[/{name}]\n" + "".join(f"@@{k}={v}\n" for k, v in args.items()) + f"[{name}/]"
        for name, args in calls
    )
    return "\n".join([text, *blocks])


@kt_tool
async def echo(text: str) -> str:
    """Give the text back."""
    return f"echoed: {text}"


class Holding(ScriptedLLM):
    """Its first answer begins and goes on once ``release`` is set."""

    def __init__(self, script, begins="Half an answer"):
        super().__init__(script)
        self.begins = begins
        self.asked, self.release = asyncio.Event(), asyncio.Event()

    async def chat(self, messages, **kwargs):
        if not self.asked.is_set():
            yield self.begins
            self.asked.set()
            await self.release.wait()
        async for chunk in super().chat(messages, **kwargs):
            yield chunk
