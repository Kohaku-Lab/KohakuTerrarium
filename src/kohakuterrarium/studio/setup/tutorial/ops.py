"""The tutorial for a server: its practice session runs on the node of the creatures."""

from typing import Any

from kohakuterrarium.studio.setup.tutorial.run import Tutorial
from kohakuterrarium.terrarium.service.node.registry import node_op


@node_op("tutorial.view")
async def view(service: Any, *, lang: str) -> dict[str, Any]:
    return await Tutorial(service).view(lang)


@node_op("tutorial.start")
async def start(service: Any, *, lang: str, demo: bool) -> None:
    await Tutorial(service).start(lang, demo=demo)


@node_op("tutorial.act")
async def act(service: Any, *, lang: str) -> dict[str, Any]:
    return await Tutorial(service).act(lang)


@node_op("tutorial.remove")
async def remove(service: Any) -> None:
    await Tutorial(service).remove()


__all__ = ["act", "remove", "start", "view"]
