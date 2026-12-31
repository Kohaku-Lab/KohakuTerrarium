"""What a server can ask of the Symbionts of an account, on the node they work in."""

from typing import Any

from kohakuterrarium.llm.media.stored import resolve_artifact_file
from kohakuterrarium.studio.manage.hosts import Hosts
from kohakuterrarium.studio.symbionts import view
from kohakuterrarium.studio.symbionts.host import SymbiontHost
from kohakuterrarium.studio.symbionts.given import place_for

hosts = Hosts("symbionts", SymbiontHost)


@hosts.op("list")
async def rows(host: SymbiontHost) -> list[dict[str, Any]]:
    """Those with a key, then those that left."""
    seated = [view.row(one) for one in host.seated()]
    return seated + [view.past_row(*record) for record in host.past()]


@hosts.op("seat")
async def seat(host: SymbiontHost, *, symbiont_id: str, name: str) -> dict[str, Any]:
    """The place of the holder of a key, made when there is none yet."""
    one = await host.seat(symbiont_id, name)
    return {"name": one.name, "cursor": one.cursor()}


@hosts.op("request")
async def request(
    host: SymbiontHost, *, symbiont_id: str, name: str, verb: str, body: dict[str, Any]
) -> dict[str, Any]:
    """Run one request of the holder of a key, seating it first if needed."""
    one = await host.seat(symbiont_id, name)
    return await one.handle(verb, body)


@hosts.op("dismiss")
async def dismiss(host: SymbiontHost, *, symbiont_id: str) -> bool:
    """End its stay; whether it had a place."""
    seated = symbiont_id in {one.symbiont.id for one in host.seated()}
    await host.dismiss(symbiont_id)
    return seated


@hosts.op("forget")
async def forget(host: SymbiontHost, *, symbiont_id: str) -> None:
    await host.forget(symbiont_id)


@hosts.op("timeline")
async def timeline(
    host: SymbiontHost, *, symbiont_id: str, limit: int, before: int | None
) -> dict[str, Any]:
    folder, _symbiont = host.find(symbiont_id)
    return view.timeline(folder, limit, before)


@hosts.op("work")
async def work(host: SymbiontHost, *, symbiont_id: str) -> list[dict[str, Any]]:
    folder, _symbiont = host.find(symbiont_id)
    return view.work(folder)


@hosts.op("user_says")
async def user_says(
    host: SymbiontHost,
    *,
    symbiont_id: str,
    text: str,
    files: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return await host.get(symbiont_id).user_says(text, files or [])


@hosts.op("room_for")
async def room_for(
    host: SymbiontHost, *, symbiont_id: str, name: str
) -> dict[str, str]:
    """Where a file that is too large for a message is written before it: ``path`` on
    this disk, and ``place``, by which the message names it."""
    place = place_for(name)
    return {"path": str(host.get(symbiont_id).folder.files / place), "place": place}


@hosts.op("user_answers")
async def user_answers(
    host: SymbiontHost,
    *,
    symbiont_id: str,
    question: str,
    action: str,
    values: dict[str, Any],
) -> dict[str, Any]:
    return host.get(symbiont_id).user_answers(question, action, values)


@hosts.op("shown_file")
async def shown_file(host: SymbiontHost, *, symbiont_id: str, path: str) -> str:
    """Where the copy of a file that it showed, or was given, lies."""
    folder, _symbiont = host.find(symbiont_id)
    return str(resolve_artifact_file(folder.files, path))


@hosts.op("user_read")
async def user_read(
    host: SymbiontHost, *, symbiont_id: str, seq: int
) -> dict[str, Any]:
    one = host.get(symbiont_id)
    one.user_read(seq)
    return view.row(one)


__all__ = ["hosts"]
