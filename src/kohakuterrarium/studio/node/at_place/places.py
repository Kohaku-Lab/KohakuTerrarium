"""``places.*``: whether a place answers, what is there, and creatures that go to one."""

import asyncio
import time
from collections.abc import Callable
from typing import Any

from kohakuterrarium.bootstrap.tools import create_tool
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.loader import ModuleLoader
from kohakuterrarium.errors import ConfigError, KTError, NotFoundError
from kohakuterrarium.hypha.errors import LineError
from kohakuterrarium.hypha.lines import docker, ssh
from kohakuterrarium.hypha.lines.called import CALLERS
from kohakuterrarium.hypha.place import CONTAINER, SSH, parse_place
from kohakuterrarium.hypha.pool import lead_to
from kohakuterrarium.hypha.works import silent
from kohakuterrarium.studio.node.at_place.files import PAGE
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.session.observers import announce_change

ANSWERS_S = 60.0
CLEAN = "kohakuterrarium.hypha.there.files:remove_kept"


@node_op("places.check")
async def check(service: Any, *, text: str) -> dict[str, Any]:
    """Whether a place answers: ``ok`` with ``about`` and ``ms``, or the ``reason``.

    The line stays open for a while, so that a creature that starts now finds it.
    """
    place = parse_place(text)
    lead, user, began = lead_to(place), object(), time.monotonic()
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
        if error.code == "host_unknown" and ssh.ACCEPTS_HOSTS and place.kind == SSH:
            reason["key"] = await ssh.host_key(place)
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
    if not ssh.ACCEPTS_HOSTS:
        raise ConfigError("Accept the key of this server in a terminal")
    if not key or await ssh.host_key(place) != key:
        raise ConfigError("The server shows another key than the one you saw")
    await ssh.host_key(place, accept=True)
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


@node_op("places.browse")
async def browse(service: Any, *, text: str, path: str | None = None) -> dict[str, Any]:
    """The folders in ``path`` at a place, before a creature works there."""
    lead, user = lead_to(parse_place(text)), object()
    lead.join(user)
    try:
        link = await asyncio.wait_for(lead.again(), ANSWERS_S)
        return await link.ask(f"{PAGE}:browse", path=path)
    finally:
        lead.leave(user)


@node_op("places.clean")
async def clean(service: Any, *, text: str, container: bool = False) -> None:
    """Take away what KT put at a place, or the whole ``container`` that KT made."""
    place = parse_place(text)
    lead = lead_to(place)
    if place.kind == CONTAINER and container:
        await lead.end()
        await docker.remove_container(place.target)
        return
    await (await asyncio.wait_for(lead.again(), ANSWERS_S)).ask(CLEAN)
    await lead.end()


@node_op("places.package_tools")
async def package_tools(service: Any, *, config_path: str) -> list[str]:
    """The tools of a creature that only the switch for packages lets go on when it
    works elsewhere."""
    return await asyncio.to_thread(_package_tools, config_path)


def _package_tools(config_path: str) -> list[str]:
    config = load_agent_config(config_path)
    loader = ModuleLoader(agent_path=config.agent_path)
    tools = (create_tool(item, loader) for item in config.tools)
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
    if agent.hands is None:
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


@node_op("places.callers")
async def callers(service: Any) -> list[str]:
    """The machines that call this KT now."""
    return CALLERS.names()


__all__ = [
    "again",
    "browse",
    "callers",
    "check",
    "clean",
    "containers",
    "know_host",
    "let_package_tools",
    "new_container",
    "package_tools",
    "work_at",
]
