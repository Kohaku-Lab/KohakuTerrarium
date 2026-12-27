"""``places.*``: whether a place answers, what is there, and creatures that go to one."""

import asyncio
import contextlib
import time
from collections.abc import Callable
from typing import Any

from kohakuterrarium.bootstrap.tools import create_tool
from kohakuterrarium.core.config.load import build_agent_config, load_agent_config
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.core.loader import CodeLeftOutError, ModuleLoader
from kohakuterrarium.errors import ConfigError, KTError, NotFoundError
from kohakuterrarium.hypha.errors import LineError
from kohakuterrarium.hypha.lines.called import CalledLine, callers_of, keep_known
from kohakuterrarium.hypha.lines.known_host import accept_host, host_key
from kohakuterrarium.hypha.place import CALLED, CONTAINER, SSH, Place, parse_place
from kohakuterrarium.hypha.pool import lead_to, whose
from kohakuterrarium.hypha.saved import opened_by_others
from kohakuterrarium.hypha.works import silent
from kohakuterrarium.packages.resolve import resolve_any_path
from kohakuterrarium.studio.node.at_place.files import PAGE
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium.config import is_recipe, load_terrarium_config
from kohakuterrarium.terrarium.service.node.registry import node_op, node_stream
from kohakuterrarium.terrarium.service.node.stream import NodePort
from kohakuterrarium.terrarium.session.observers import announce_change
from kohakuterrarium.utils.deferred import deferred_module

docker = deferred_module("kohakuterrarium.hypha.lines.docker")

ANSWERS_S = 60.0
CLEAN = "kohakuterrarium.hypha.there.files:remove_kept"


@node_op("places.check")
async def check(service: Any, *, text: str) -> dict[str, Any]:
    """Whether a place answers: ``ok`` with ``about`` and ``ms``, or the ``reason``.

    The line stays open for a while, so that a creature that starts now finds it.
    """
    place = parse_place(text)
    lead = lead_to(place, whose(service.engine, place))
    user, began = object(), time.monotonic()
    lead.join(user)
    try:
        link = await asyncio.wait_for(lead.again(), ANSWERS_S)
        took = (time.monotonic() - began) * 1000
        about = dict(link.about)
        if place.folder:
            named = {"folder": "", "path": place.folder}
            about["folder"] = await link.ask(f"{PAGE}:is_folder", **named)
        return {"ok": True, "about": about, "ms": round(took)}
    except LineError as error:
        reason = error.payload()
        if error.code == "host_unknown" and place.kind == SSH:
            reason["key"] = await host_key(place)
        return {"ok": False, "reason": reason}
    except asyncio.TimeoutError:
        said = f"{place.label} did not answer within {ANSWERS_S:g} s"
        return {"ok": False, "reason": LineError(said, "no_answer").payload()}
    finally:
        lead.leave(user)


@node_op("places.know_host")
async def know_host(service: Any, *, text: str, key: str) -> dict[str, Any]:
    """Accept the key of a server that the user has seen; another one is refused."""
    place = parse_place(text)
    try:
        await accept_host(place, key)
    except LineError as error:
        return {"ok": False, "reason": error.payload()}
    return await check(service, text=text)


@node_op("places.containers")
async def containers(service: Any) -> dict[str, Any]:
    """The containers of this computer, or why there are none to show."""
    return await docker.containers()


@node_op("places.new_container", job=True)
async def new_container(
    service: Any, *, image: str = "", progress: Callable[..., None]
) -> dict[str, Any]:
    """Make a container to work in; its text."""

    def say(line: str) -> None:
        progress(text=line.strip()[:200])

    try:
        return {"text": (await docker.new_container(image, say)).text}
    except LineError as error:
        raise ConfigError(str(error)) from error


@node_op("places.clean")
async def clean(service: Any, *, text: str, container: bool = False) -> None:
    """Take away what KT put at a place, or the whole ``container`` that KT made."""
    place = parse_place(text)
    lead = lead_to(place, whose(service.engine, place))
    if place.kind == CONTAINER and container:
        await lead.end()
        await docker.remove_container(place.target)
        if lead.is_used:
            # Who works there is told that it is gone.
            with contextlib.suppress(LineError):
                await lead.again()
        return
    await (await asyncio.wait_for(lead.again(), ANSWERS_S)).ask(CLEAN)
    await lead.end()


@node_op("places.package_tools")
async def package_tools(service: Any, *, config_path: str) -> list[str]:
    """The tools of a creature or a team that only the switch for packages lets go on
    when it works elsewhere."""
    return await asyncio.to_thread(_package_tools, config_path)


def _package_tools(config_path: str) -> list[str]:
    path = resolve_any_path(config_path)
    if not is_recipe(path):
        return _silent_of(load_agent_config(path))
    recipe = load_terrarium_config(path)
    members = [*recipe.creatures, *([recipe.root] if recipe.root else ())]
    found = set()
    for one in members:
        found |= {*_silent_of(build_agent_config(one.config_data, one.base_dir))}
    return sorted(found)


def _silent_of(config: AgentConfig) -> list[str]:
    loader, tools = ModuleLoader(agent_path=config.agent_path), []
    for item in config.tools:
        try:
            tools.append(create_tool(item, loader))
        except CodeLeftOutError:
            # An account without commands does not get it anywhere.
            continue
    return silent([tool for tool in tools if tool is not None])


@node_op("places.work_at")
async def work_at(
    service: Any,
    *,
    creature_id: str,
    works_at: str,
    folder: str = "",
    package_tools_here: bool | None = None,
) -> dict[str, Any]:
    """Let a creature work at another place, or here in ``folder`` when it is empty."""
    engine = service.engine
    try:
        creature = engine.get_creature(creature_id)
    except KeyError:
        raise NotFoundError(f"creature {creature_id!r} not found") from None
    facts = await creature.agent.work_at(
        works_at, folder=folder, packages=package_tools_here
    )
    pwd = creature.agent.workspace.get()
    creature.build_pwd = pwd
    known = meta_for(engine).get(creature.graph_id)
    if known is not None and len(engine.get_graph(creature.graph_id).creature_ids) == 1:
        known["pwd"] = pwd
    await engine.checkpoint_graph(creature.graph_id)
    announce_change(engine, creature.graph_id)
    return {"works_at": facts, "pwd": pwd}


@node_op("places.again")
async def again(service: Any, *, creature_id: str) -> dict[str, Any]:
    """Try the line of a creature again; its facts, also when it does not open."""
    agent = service.engine.get_creature(creature_id).agent
    if hands_of(agent) is None:
        raise ConfigError("This creature works on the computer it lives on")
    try:
        await agent.hands.connect()
    except (KTError, asyncio.TimeoutError):
        pass
    return {"works_at": agent.place_facts()}


@node_op("places.let_package_tools")
async def let_package_tools(
    service: Any, *, creature_id: str, allowed: bool
) -> dict[str, Any]:
    """Whether tools of packages that say nothing run on this computer."""
    creature = service.engine.get_creature(creature_id)
    creature.agent.let_package_tools(allowed)
    await service.engine.checkpoint_graph(creature.graph_id)
    return {"works_at": creature.agent.place_facts()}


@node_op("places.account")
async def account_of(service: Any) -> str:
    """The account whose machines call this node, as :func:`whose` tells it."""
    return whose(service.engine)


@node_op("places.callers")
async def callers(service: Any) -> list[str]:
    """The machines that call this KT now."""
    return callers_of(whose(service.engine)).names()


@node_op("places.let_go")
async def let_go(service: Any, *, name: str) -> list[str]:
    """End the line of a machine that calls for good; those that still call."""
    calling = callers_of(whose(service.engine))
    if (line := calling.line_of(name)) is not None:
        await line.let_go()
        calling.drop(line)
    return calling.names()


class _Pipe:
    """What a line writes to the machine that called, through the server."""

    def __init__(self, port: NodePort) -> None:
        self._port = port

    async def send(self, data: bytes) -> None:
        await self._port.send({"data": data})

    async def close(self, code: int) -> None:
        self._port.put_nowait({"close": code})


@node_stream("places.lend")
async def lend(
    service: Any,
    port: NodePort,
    *,
    name: str,
    again: bool,
    mark: str = "",
    chosen: bool = False,
) -> None:
    """A machine that called the server lends its hands to the creatures of this node;
    see :meth:`Callers.add`."""
    line, account = CalledLine(name, _Pipe(port)), whose(service.engine)
    calling = await asyncio.to_thread(callers_of, account)
    taken = await asyncio.to_thread(opened_by_others, account)
    name, former = calling.add(line, again=again, mark=mark, chosen=chosen, taken=taken)
    port.ready({"name": name})
    if former is not None:
        await former.let_go()
        former.end()
    lead_to(Place(CALLED, name), account).try_now()
    await asyncio.to_thread(keep_known, account, dict(calling.known))

    async def bring() -> None:
        while "data" in (frame := await port.receive()):
            line.feed(frame["data"])

    coming, over = asyncio.create_task(bring()), asyncio.create_task(line.over.wait())
    try:
        await asyncio.wait({coming, over}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        coming.cancel()
        over.cancel()
        line.end()
        calling.drop(line)


__all__ = [
    "account_of",
    "again",
    "callers",
    "check",
    "clean",
    "containers",
    "know_host",
    "lend",
    "let_go",
    "let_package_tools",
    "new_container",
    "package_tools",
    "work_at",
]
