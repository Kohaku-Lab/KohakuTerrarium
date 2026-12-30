"""What a server can ask of the Gems of an account, on the node they live in."""

import asyncio
import base64
import time
from collections.abc import Callable
from typing import Any

from kohakuterrarium.errors import ConflictError, InvalidRequestError
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.studio.chat.apps import chat_apps
from kohakuterrarium.studio.gems import view
from kohakuterrarium.studio.gems.book import told
from kohakuterrarium.studio.gems.book.store import LineChangedError
from kohakuterrarium.studio.gems.host.gem import LivingGem
from kohakuterrarium.studio.gems.host.earlier import standing
from kohakuterrarium.studio.gems.host.host import GemHost
from kohakuterrarium.studio.gems.rhythm.times import (
    parse_wake,
    zone_of,
    zone_to_keep,
)
from kohakuterrarium.studio.gems.uses import a_month, beside, its_own
from kohakuterrarium.studio.identity.ui_prefs import language_of
from kohakuterrarium.studio.manage.hosts import Hosts, Operation
from kohakuterrarium.studio.manage.targets import session_path
from kohakuterrarium.studio.usage.report import DAYS
from kohakuterrarium.studio.usage.spent import Sum
from kohakuterrarium.utils.timing.happenings import Happening

hosts = Hosts("gems", GemHost)


def _gem_op(name: str) -> Callable[[Operation], Operation]:
    """Offer ``async (gem, **args)`` as an operation that names the Gem ``gem_id``."""

    def register(run: Operation) -> Operation:
        async def ask(host: GemHost, *, gem_id: str, **args: Any) -> Any:
            return await run(host.get(gem_id), **args)

        ask.__module__, ask.__qualname__ = run.__module__, run.__qualname__
        hosts.op(name)(ask)
        return run

    return register


# All of them


@hosts.op("list")
async def rows(host: GemHost) -> list[dict[str, Any]]:
    rows = [view.row(gem) for gem in host.living()]
    return rows + [view.elsewhere_row(gem) for gem in host.elsewhere()]


@hosts.op("happened")
async def happened(host: GemHost, *, happening: dict[str, Any]) -> list[dict[str, str]]:
    """Tell all of them; ``{id, name}`` of those it wakes."""
    told = Happening(**happening)
    woken = [living.gem for living in host.living() if living.happened(told)]
    return [{"id": gem.id, "name": gem.name} for gem in woken]


@hosts.op("options")
async def options(host: GemHost) -> dict[str, Any]:
    git = await asyncio.to_thread(host.looks_after_git)
    memory = await asyncio.to_thread(standing)
    everywhere = host.engine.limits is None
    return view.options(everywhere=everywhere, git=git, memory=memory)


@hosts.op("month")
async def month(host: GemHost, *, model: str, gem_id: str) -> dict[str, Any]:
    """What a month uses with ``model``, of a new Gems where ``gem_id`` is empty."""
    gem = host.get(gem_id) if gem_id else None
    return await asyncio.to_thread(a_month, gem, model)


@hosts.op("memory_model")
async def memory_model(host: GemHost, *, model: str, gem_id: str) -> dict[str, Any]:
    """What remembers earlier things beside ``model``, for a new Gems without ``gem_id``."""
    gem = host.get(gem_id) if gem_id else None
    return await asyncio.to_thread(beside, gem, model)


@hosts.op("create")
async def create(
    host: GemHost, *, values: dict[str, Any], zone: str = ""
) -> dict[str, Any]:
    """A new Gems; its day follows ``zone`` unless its settings name another."""
    if kept := zone_to_keep(zone, time.time()):
        settings = {"timezone": kept, **(values.get("settings") or {})}
        values = {**values, "settings": settings}
    return view.whole(await host.create(values))


@hosts.op("change")
async def change(
    host: GemHost, *, gem_id: str, values: dict[str, Any]
) -> dict[str, Any]:
    return view.whole(await host.change(gem_id, values))


@hosts.op("remove")
async def remove(host: GemHost, *, gem_id: str) -> None:
    await host.remove(gem_id)


# The book about the user


@hosts.op("book")
async def book(host: GemHost) -> dict[str, Any]:
    pages = await asyncio.to_thread(host.book.read)
    language = await asyncio.to_thread(language_of, host.user_id)
    portrait = told.PORTRAIT_TITLES.get(language, told.PORTRAIT_TITLES["en"])
    return {"pages": told.view(pages, _names(host), portrait, _live(host))}


@hosts.op("add_line")
async def add_line(
    host: GemHost, *, page: str, text: str, due: str = ""
) -> dict[str, Any]:
    line = await asyncio.to_thread(host.book.add, page, text, now=host.now(), due=due)
    return told.line_view(line, _names(host), _live(host))


@hosts.op("change_line")
async def change_line(
    host: GemHost,
    *,
    line_id: str,
    text: str | None,
    page: str | None,
    was: str | None,
    due: str | None = None,
) -> dict[str, Any]:
    """``{line}``, or ``{newer}`` when it does not say ``was`` any more."""
    try:
        line = await asyncio.to_thread(
            host.book.change,
            line_id,
            now=host.now(),
            text=text,
            page=page,
            was=was,
            due=due,
        )
    except LineChangedError as exc:
        return {"newer": told.line_view(exc.line, _names(host), _live(host))}
    return {"line": told.line_view(line, _names(host), _live(host))}


@hosts.op("remove_line")
async def remove_line(host: GemHost, *, line_id: str) -> None:
    await asyncio.to_thread(host.book.remove, line_id, now=host.now())


@hosts.op("restore_line")
async def restore_line(host: GemHost, *, line_id: str) -> dict[str, Any]:
    line = await asyncio.to_thread(host.book.restore, line_id, now=host.now())
    return told.line_view(line, _names(host), _live(host))


@hosts.op("rename_page")
async def rename_page(host: GemHost, *, page_id: str, title: str) -> dict[str, str]:
    page = await asyncio.to_thread(host.book.rename, page_id, title, now=host.now())
    return {"id": page.id, "title": page.title}


def _names(host: GemHost) -> dict[str, str]:
    return {one.id: one.name for one in host.living()}


def _live(host: GemHost) -> dict[str, str]:
    """The sessions of the Gems that run now, by their file."""
    sessions = [one.session.id for one in host.living()]
    return {session_path(host.service, one): one for one in sessions if one}


@hosts.op("remove_look")
async def remove_look(host: GemHost, *, look: str) -> dict[str, str]:
    """Remove a look the user made; the new looks of the Gems that had it."""
    return await host.remove_look(look)


# One of them


@_gem_op("show")
async def show(gem: LivingGem) -> dict[str, Any]:
    return view.whole(gem)


@_gem_op("open")
async def open_session(gem: LivingGem) -> dict[str, str]:
    """The session to talk to it in, loaded if needed."""
    creature = await gem.session.ready()
    return {"session_id": gem.session.id, "creature_id": creature.creature_id}


@_gem_op("wake")
async def wake(gem: LivingGem) -> dict[str, Any]:
    gem.wake_now()
    return view.row(gem)


@_gem_op("rest")
async def rest(gem: LivingGem, *, until: float | None, end: bool) -> dict[str, Any]:
    await gem.rest(until, end=end)
    return view.row(gem)


@_gem_op("user_answers")
async def user_answers(
    gem: LivingGem, *, question: str, action: str, values: dict[str, Any]
) -> dict[str, str]:
    """The answer of the user to a question of the Gem, as pressed in its session."""
    creature = gem.session.creature
    if question not in {one["id"] for one in view.questions(gem)}:
        raise ConflictError("This has been answered or replaced already.")
    reply = UIReply(question, action, values, timestamp=time.time())
    _taken, status = creature.agent.output_router.submit_reply_with_status(reply)
    return {"status": status}


@_gem_op("diary")
async def diary(gem: LivingGem, *, limit: int, before: int | None) -> dict[str, Any]:
    entries = gem.folder.diary.page(limit, before)
    more = bool(entries) and bool(gem.folder.diary.page(1, entries[-1]["seq"]))
    return {"entries": [view.diary_entry(e) for e in entries], "more": more}


@_gem_op("used")
async def used(gem: LivingGem) -> dict[str, Any]:
    """Tokens and money of the last days: its own session and those it started."""
    total = Sum()
    for _session, one in await asyncio.to_thread(its_own, gem, DAYS):
        total.add(one)
    return {"days": DAYS, "tokens": total.tokens, **total.cost}


@_gem_op("work")
async def work(gem: LivingGem) -> list[dict[str, Any]]:
    return [view.entry(item, gem.gem.settings) for item in gem.folder.work]


@_gem_op("set_work")
async def set_work(
    gem: LivingGem, *, item_id: str | None, values: dict[str, Any]
) -> dict[str, Any]:
    """Add an entry, or change ``item_id``."""
    item = await gem.set_work(item_id, _work_values(values, gem))
    return view.entry(item, gem.gem.settings)


@_gem_op("remove_work")
async def remove_work(gem: LivingGem, *, item_id: str) -> None:
    gem.change(lambda: gem.folder.work.remove(item_id))


@_gem_op("results")
async def results(gem: LivingGem, *, limit: int) -> list[dict[str, Any]]:
    return gem.folder.results.newest(limit)


@_gem_op("result_opened")
async def result_opened(gem: LivingGem, *, result_id: str) -> dict[str, Any]:
    return await asyncio.to_thread(gem.folder.results.opened, result_id, now=gem.now())


def _work_values(values: dict[str, Any], gem: LivingGem) -> dict[str, Any]:
    """The fields of a request as those of an entry; an empty wake ends its times."""
    values = dict(values)
    if "wake" not in values:
        return values
    text = values["wake"].strip()
    values["wake"] = None
    if text and text.lower() != "none":
        try:
            values["wake"] = parse_wake(
                text, gem.now(), zone_of(gem.gem.settings.timezone)
            )
        except ValueError as exc:
            raise InvalidRequestError(str(exc)) from exc
    return values


# Its chat apps


@_gem_op("chat")
async def chat(gem: LivingGem) -> dict[str, Any]:
    apps = await asyncio.to_thread(chat_apps)
    return {"apps": apps, "links": gem.places.door.show()}


@_gem_op("chat_symbols")
async def chat_symbols(gem: LivingGem) -> list[dict[str, str]]:
    return gem.places.door.symbols.show()


@_gem_op("chat_symbol_picture")
async def chat_symbol_picture(gem: LivingGem, *, key: str) -> dict[str, str]:
    content, kind = await gem.places.door.symbols.picture(key)
    return {"kind": kind, "content": base64.b64encode(content).decode("ascii")}


@_gem_op("add_link")
async def add_link(
    gem: LivingGem, *, app: str, token: str, language: str
) -> dict[str, Any]:
    link = await gem.places.add_link(app, token, language)
    return _link_row(gem, link.id)


@_gem_op("check_link")
async def check_link(gem: LivingGem, *, link_id: str) -> dict[str, Any]:
    await gem.places.door.check_link(link_id)
    return _link_row(gem, link_id)


@_gem_op("remove_link")
async def remove_link(gem: LivingGem, *, link_id: str) -> None:
    await gem.places.door.remove_link(link_id)


@_gem_op("change_place")
async def change_place(
    gem: LivingGem, *, link_id: str, place_id: str, values: dict[str, Any]
) -> dict[str, Any]:
    key = f"{link_id}/{place_id}"
    gem.places.door.change_place(key, values)
    rows = _link_row(gem, link_id)["places"]
    return next(row for row in rows if row["key"] == key)


@_gem_op("remove_place")
async def remove_place(gem: LivingGem, *, link_id: str, place_id: str) -> None:
    await gem.places.door.remove_place(f"{link_id}/{place_id}")


def _link_row(gem: LivingGem, link_id: str) -> dict[str, Any]:
    return next(row for row in gem.places.door.show() if row["id"] == link_id)


__all__ = ["hosts"]
