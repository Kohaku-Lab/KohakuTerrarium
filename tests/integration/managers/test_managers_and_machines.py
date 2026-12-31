"""Integration: those who manage KT, and the sessions that run on another machine.

A Gems and an agent from outside KT live beside the engine of the host. The host, its
worker, the files and the resume are the real ones; the models are scripted.
"""

import asyncio
import json
import os
import re
import time
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path

import pytest

from kohakuterrarium.bootstrap import agent_init
from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.llm.deferred_provider import NO_MODEL_CHOSEN
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.modules.trigger import SchedulerTrigger
from kohakuterrarium.session.pearls.record import new_version
from kohakuterrarium.studio.gems.host.host import GemHost
from kohakuterrarium.studio.gems.ops import happened
from kohakuterrarium.studio.happenings import Happenings
from kohakuterrarium.studio.manage import calling
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.rooms import manager_id
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.registry import session_pwd
from kohakuterrarium.studio.symbionts.host import SymbiontHost
from kohakuterrarium.terrarium import LocalTerrariumService
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.open_folders import OpenFolders
from kohakuterrarium.utils.file.lock import FileLock
from kohakuterrarium.utils.timing.happenings import Happening

from tests.helpers.managers.gem_life import CREATURE, MONDAY, call, new_life
from tests.helpers.waiting import wait_until
from tests.integration.machines.test_adapters import (  # noqa: F401
    _reset_inproc,
    _worker_cluster,
)

pytestmark = pytest.mark.timeout(180)


class _Shop:
    """The managers of a host, and what happens on its worker."""

    def __init__(self, cluster, life, minds) -> None:
        self.cluster, self.life, self.minds = cluster, life, minds
        self.here = life.engine = cluster.service.engine
        life.service = LocalTerrariumService(self.here)
        reach = Reach(session_dir=cluster.sessions, server=self._facts)
        life.host = GemHost(life.service, reach, life.clock)
        self.guests = SymbiontHost(life.service, reach, life.clock)

    async def open(self, helper: str) -> None:
        await self.life.host.start()
        await self.guests.start()
        self.claude = await self.guests.seat("guest_1", "claude")
        settings = {"timezone": "UTC", "worker": helper}
        jewel = str(self.life.folder / "jewel")
        await self.life.host.create(
            {"name": "Ruby", "creature": jewel, "settings": settings}
        )
        await wait_until(lambda: self.life.wakes())

    def _facts(self) -> dict:
        """What the server tells of the machines."""
        names = sorted(self.cluster.service.connected_nodes())
        rows = [{"name": name, "version": "3.0", "private": True} for name in names]
        return {"machines": {"takes": True, "connected": rows, "away": []}}

    async def close(self) -> None:
        await self.guests.stop()
        await self.life.host.stop()

    @property
    def there(self):
        return self.cluster.workers["w1"][1]

    def far(self, name: str = ""):
        """The first creature of the worker, or the one called ``name``."""
        return [c for c in self.there.list_creatures() if name in ("", c.name)][0]

    def beside(self):
        """The creature of this computer that is not the Gems."""
        home = self.life.ruby.session.id
        return next(c for c in self.here.list_creatures() if c.graph_id != home)

    def folder_there(self) -> Path:
        """Where the session of the worker works."""
        return Path(session_pwd(self.there, self.far().graph_id))

    async def asks_before_tools(self, on: bool) -> None:
        creature = self.far()
        await self.cluster.service.toggle_plugin(creature.creature_id, "permgate", on)

    def said_to(self, creature) -> str:
        return str(creature.agent.controller.conversation.to_messages())

    async def gem(self, tool: str, **args) -> str:
        """What a tool of the Gems says when it is called in a wake."""
        told: list[str] = []
        self.minds.gem = [call(tool, **args), lambda read: told.append(read) or "Seen."]
        self.life.ruby.wake_now()
        await wait_until(lambda: told, timeout=30, what=f"{tool} {args}")
        await wait_until(lambda: not self.life.ruby.is_busy())
        return told[0]

    async def woken(self, *words: str) -> str:
        """The wake in which the Gems reads all of ``words``, after some time passed."""

        def read() -> str:
            texts = self.minds.read[self._read :]
            return next((t for t in texts if all(w in t for w in words)), "")

        for _ in range(600):
            if found := read():
                return found
            await self.life.clock.advance(30, lambda: asyncio.sleep(0.05))
        raise AssertionError(f"not woken with {words}: {self.minds.read[self._read:]}")

    def from_now(self) -> None:
        self._read = len(self.minds.read)

    @asynccontextmanager
    async def away(self):
        """The connection to the worker is lost meanwhile; what it runs goes on."""
        nodes = self.cluster.service.connected_nodes
        await self.cluster.host.block_client("w1")
        await wait_until(lambda: "w1" not in nodes())
        try:
            yield
        finally:
            self.cluster.host.unblock_client("w1")
        await wait_until(lambda: "w1" in nodes(), timeout=30)

    def only_there(self, word: str) -> None:
        """The session runs once, on the worker, and nothing of it here."""
        assert [g.graph_id for g in self.there.list_graphs()] == [word]
        home = {self.life.ruby.session.id}
        assert {g.graph_id for g in self.here.list_graphs()} == home


async def test_a_session_on_a_worker_is_managed_like_one_here(
    tmp_path, _reset_inproc, monkeypatch  # noqa: F811
):
    life, minds = new_life(tmp_path, monkeypatch, MONDAY)
    helper = str(tmp_path / "helper")
    async with _worker_cluster(tmp_path, monkeypatch, "w1") as cluster:
        shop = _Shop(cluster, life, minds)
        await shop.open(helper)
        site = tmp_path / "site"
        site.mkdir()
        started = await lifecycle.start_creature(
            cluster.service,
            config_path=helper,
            name="helper",
            on_node="w1",
            pwd=str(site),
        )
        word = started.session_id
        try:
            await _written_to(shop, word)
            await _changed(shop, word, helper)
            await _at_its_times(shop, word)
            await _cleaned_up_here(shop, tmp_path)
            await _files_there(shop)
            await _outside_agent(shop, word)
            await _machine_away(shop, word)
            await _done_once_it_is_back(shop, word, helper)
            await _handed_in_there(shop, word)
            await _resumed_there(shop, word)
        finally:
            await shop.close()
            close_session_index()


async def _written_to(shop, word):
    """It is listed, gets words, wakes the Gems with its answer, asks and writes back."""
    assert f'{word} "helper"' in (listed := await shop.gem("kt_look"))
    assert "helper on w1: idle" in listed
    shop.from_now()
    said = await shop.gem("kt_send", to=word, text="count them")
    assert "has it" in said
    await shop.woken("helper", "Work finished: 42.")
    assert "[direct from Ruby]" in shop.said_to(shop.far())
    assert "count them" in shop.said_to(shop.far())
    kept = {"media_type": "text/html"}
    page = new_version("map", "page", "A map", "pearls/map.html", **kept)
    shop.far().agent.session_store.append_event("helper", "pearl_version", page)
    looked = await shop.gem("kt_look", at=word)
    assert "helper (on w1): ready" in looked and "Work finished: 42." in looked
    assert 'Made 1 in all, listed on [Pearls](/?open=pearls): "A map" (page)' in looked

    await shop.asks_before_tools(False)
    shop.from_now()
    await shop.gem("kt_send", to=f"{word}/helper", text="ask first")
    woken = await shop.woken("Blue or red?")
    asked = re.search(r"answer with kt_send to (\S+)", woken)[1]
    assert asked in await shop.gem("kt_look", at="waiting")
    assert "has your answer" in await shop.gem("kt_send", to=asked, text="Blue")
    await wait_until(lambda: "All done." in shop.said_to(shop.far()))
    assert "Blue" in shop.said_to(shop.far())

    # What nobody stands still for is asked, listed and answered from here too.
    shop.from_now()
    await shop.gem("kt_send", to=f"{word}/helper", text="hand it in")
    woken = await shop.woken("Take it in?")
    asked = re.search(r"answer with kt_send to (\S+)", woken)[1]
    assert asked in await shop.gem("kt_look", at="waiting")
    assert f"asks {asked}: Take it in?" in await shop.gem("kt_look")
    assert "has your answer" in await shop.gem("kt_send", to=asked, text="Gladly")
    await wait_until(lambda: "Gladly" in shop.said_to(shop.far()))
    assert "Nobody waits" in await shop.gem("kt_look", at="waiting")

    shop.from_now()
    await shop.far().run("please call the gem", timeout=10)
    letter = await shop.woken("please help me")
    assert "helper" in letter
    shop.only_there(word)


async def _changed(shop, word, helper):
    """Channel, name, members and turns of it are changed from here."""
    args = '{"name": "news", "listen": ["helper"], "send": ["helper"]}'
    said = await shop.gem("kt_change", action="channel", at=word, args=args)
    assert "#news is ready" in said, said
    said = await shop.gem("kt_send", to=f"{word}/#news", text="@all hear this")
    assert "Sent to #news" in said, said
    await wait_until(lambda: "all hear this" in shop.said_to(shop.far()))
    assert "Ruby" in (said := await shop.gem("kt_look", at=f"{word}/#news"))
    assert "all hear this" in said
    await _called_there(shop, word)

    args = f'{{"with": "{helper}", "name": "second", "listen": ["news"]}}'
    args = args.replace("\\", "\\\\")
    said = await shop.gem("kt_change", action="add_creature", at=word, args=args)
    assert "second has joined" in said, said
    assert "news" in shop.far("second").listen_channels
    wire = {"action": "wire", "at": f"{word}/helper"}
    said = await shop.gem("kt_change", **wire, args='{"to": "second"}')
    assert "now goes to second" in said, said
    wires = partial(shop.there.list_output_wiring, shop.far("helper").creature_id)
    assert len(wires()) == 1
    said = await shop.gem("kt_change", **wire, args='{"to": "second", "remove": true}')
    assert "no longer go to second" in said and wires() == [], said
    second = f"{word}/second"
    said = await shop.gem("kt_change", action="remove_creature", at=second)
    assert "second has left" in said, said
    assert [c.name for c in shop.there.list_creatures()] == ["helper"]
    args = '{"model": "openai/gpt-5.4-nano"}'
    said = await shop.gem("kt_change", action="model", at=f"{word}/helper", args=args)
    assert "now uses openai/gpt-5.4-nano" in said, said
    assert shop.far().agent.llm_identifier() == "openai/gpt-5.4-nano"
    args = '{"name": "Counting"}'
    said = await shop.gem("kt_change", action="rename", at=word, args=args)
    assert 'now called "Counting"' in said, said
    assert f'{word} "Counting"' in await shop.gem("kt_look")
    shop.only_there(word)


async def _at_its_times(shop, word):
    """It wakes by the clock on whatever machine it is moved to, and only while it runs."""
    at = {"action": "times", "at": f"{word}/helper"}
    assert "daily_at" in await shop.gem("kt_change", **at, args='{"prompt": "x"}')
    args = '{"daily_at": "09:00", "days": "mon thu", "prompt": "Look", "name": "news"}'
    said = await shop.gem("kt_change", **at, args=args)
    assert "wakes daily at 09:00 on mon, thu by itself now" in said, said
    assert "Wakes daily at 09:00" in await shop.gem("kt_look", at=word)
    await _by_what_happens(shop, at, word)

    move = {"action": "move", "at": word}
    said = await shop.gem("kt_change", **move, args='{"machine": "w9"}')
    assert "w9 is no machine that can take it" in said, said
    shop.only_there(word)
    here = {"with": word, "machine": "this computer"}
    said = await shop.gem("kt_start", **here, task="go on", title="Counting")
    assert "continued" in said and "wakes daily at 09:00" in said, said
    assert shop.there.list_graphs() == []
    assert word in [g.graph_id for g in shop.here.list_graphs()]
    await shop.gem("kt_change", action="stop", at=word)
    said = await shop.gem("kt_look", at=word)
    assert "only while it runs, so not now (news): Look" in said, said
    said = await shop.gem("kt_change", action="stop", at=word)
    assert "nothing to stop" in said, said
    said = await shop.gem("kt_change", **move, args='{"machine": "w1"}')
    assert f"{word} runs on w1 now" in said, said
    shop.only_there(word)
    assert _times(shop.far()) == ["09:00"]
    said = await shop.gem("kt_change", **at, args='{"remove": "news"}')
    assert "no longer wakes daily at 09:00" in said, said
    assert _times(shop.far()) == []
    await shop.gem("kt_send", to=word, text="go on")
    await wait_until(lambda: shop.far().turn_status()["state"] == "completed")


async def _by_what_happens(shop, at, word):
    """The phone of the user touches a tag: who waits for that wakes, here and there."""
    args = '{"what": "tag", "which": "desk", "prompt": "Tidy it", "name": "tidy"}'
    said = await shop.gem("kt_change", **at, args=args)
    assert "wakes when tag desk by itself now." in said, said
    assert "Wakes when tag desk" in await shop.gem("kt_look", at=word)
    item = await shop.gem("kt_work", what="water the plants", wake="when tag desk")
    assert "when tag desk" in item, item

    async def ask_gems(operation, **about):
        assert operation == "happened"
        return await happened(shop.life.host, **about)

    now = time.time()
    happenings = Happenings(shop.cluster.sessions)
    shop.from_now()
    touched = Happening("phone", "tag", now, "desk")
    answer = await happenings.take(shop.cluster.service, ask_gems, touched)
    assert answer["status"] == "taken"
    places = [(one["name"], one["place"]) for one in answer["woken"]]
    assert places == [("Ruby", "gems/ruby"), ("helper", f"session/{word}")]
    await shop.woken("it happened: tag", "water the plants")
    await wait_until(lambda: "Tidy it" in shop.said_to(shop.far()))
    said = await shop.gem("kt_change", **at, args='{"remove": "tidy"}')
    assert "no longer wakes when tag desk" in said, said


def _times(creature) -> list[str]:
    triggers = creature.agent.trigger_manager.iter_triggers()
    return [one.daily_at for one in triggers if isinstance(one, SchedulerTrigger)]


async def _cleaned_up_here(shop, folder):
    """A time that its config names stays away once it is taken; what is over is put away."""
    nightly = folder / "nightly"
    nightly.mkdir()
    times = "triggers:\n  - {type: schedule, daily_at: '03:00', prompt: Report}\n"
    (nightly / "config.yaml").write_text(CREATURE.format(name="nightly") + times)
    wanted = {"with": str(nightly), "task": "Every night", "title": "Night"}
    said = await shop.gem("kt_start", **wanted)
    assert "wakes daily at 03:00 by itself" in said, said
    word = re.search(r'(\S+) "[^"]+" started', said)[1]
    creature = shop.beside()
    await wait_until(lambda: creature.turn_status()["state"] == "completed")
    args = '{"remove": "schedule_builtin"}'
    said = await shop.gem("kt_change", action="times", at=word, args=args)
    assert "no longer wakes" in said, said
    await shop.gem("kt_change", action="stop", at=word)
    assert "Wakes" not in await shop.gem("kt_look", at=word)
    args = '{"name": "Nights"}'
    said = await shop.gem("kt_change", action="rename", at=word, args=args)
    assert "was only saved and runs again" in said, said
    creature = shop.beside()
    await wait_until(lambda: creature.is_running)
    await wait_until(lambda: _times(creature) == [])
    await shop.gem("kt_change", action="stop", at=word)

    said = await shop.gem("kt_change", action="end", at=word)
    assert "is finished and stays in the history" in said, said
    assert word in await shop.gem("kt_look", at="recent")
    said = await shop.gem("kt_change", action="hide", at=word)
    assert "is archived" in said, said
    recent = await shop.gem("kt_look", at="recent")
    listed, _, archived = recent.partition(
        "Archived, so not in the lists of the user: "
    )
    assert word not in listed and f'{word} "Nights"' in archived, recent
    await shop.gem("kt_change", action="hide", at=word, args='{"on": false}')
    assert word in await shop.gem("kt_look", at="recent")


async def _files_there(shop):
    """Of what is written in its folder the Gems hears at its next look."""
    await shop.gem("kt_look")
    page = shop.folder_there() / "page.html"
    page.write_text("new", "utf-8")
    now = shop.life.clock.now()
    os.utime(page, (now, now))
    await shop.life.clock.advance(60, lambda: asyncio.sleep(0.05))
    told = await _look(shop)
    assert " on w1 (" in told and "written page.html (" in told
    await shop.life.clock.advance(60, lambda: asyncio.sleep(0.05))
    assert "page.html" not in await _look(shop)
    # What is written there while it cannot be asked is told when it is back, once.
    async with shop.away():
        assert " on w1 (cannot be asked now)" in await _look(shop)
        await shop.life.clock.advance(60, lambda: asyncio.sleep(0.05))
        page.write_text("newer", "utf-8")
        now = shop.life.clock.now()
        os.utime(page, (now, now))
        await shop.life.clock.advance(60, lambda: asyncio.sleep(0.05))
        assert " on w1 (cannot be asked now)" in await _look(shop)
    await shop.life.clock.advance(60, lambda: asyncio.sleep(0.05))
    assert "written page.html (" in await _look(shop)
    await shop.life.clock.advance(60, lambda: asyncio.sleep(0.05))
    assert "page.html" not in await _look(shop)


async def _look(shop) -> str:
    """What the Gems reads when its user wakes it."""
    await wait_until(lambda: not shop.life.ruby.is_busy())
    shop.from_now()
    shop.life.ruby.wake_now()
    return await shop.woken("the user woke you")


async def _outside_agent(shop, word):
    """An agent from outside KT sees it, gets a whole answer and allows a call."""
    claude, creature = shop.claude, shop.far()
    seen = await claude.handle("who", {})
    [far] = [one for one in seen["sessions"] if one["name"] == word]
    [counting] = far["creatures"]
    assert counting["name"] == "helper"
    assert counting["state"].startswith("on w1: ready")

    cursor = claude.cursor()
    asked = await claude.handle("send", {"to": word, "text": "count", "ask": True})

    async def news():
        await shop.life.clock.advance(30, lambda: asyncio.sleep(0.05))
        return (await claude.handle("wait", {"cursor": cursor, "timeout": 0}))[
            "messages"
        ]

    for _ in range(200):
        if found := await news():
            break
    assert [(m["reply_to"], m["text"]) for m in found] == [
        (asked["id"], "Work finished: 42.")
    ]

    await shop.asks_before_tools(True)
    line = "[direct from x] change the file"
    turn = asyncio.create_task(creature.run(line, timeout=20))

    def waits_with(tool: str) -> str:
        asks = (creature.turn_status() or {}).get("ask") or {"id": ""}
        return asks["id"] if (asks.get("tool") or "") == tool else ""

    await wait_until(lambda: waits_with("write"))
    looked = await claude.handle("call", {"tool": "kt_look", "args": {"at": "waiting"}})
    assert "waits for approval of write" in looked["text"]
    done = await claude.handle("decide", {"to": word, "allow": True})
    assert "write of" in done["text"] and "is allowed" in done["text"]
    await turn
    turn = asyncio.create_task(creature.run("[direct from x] ask first", timeout=20))
    question = await wait_until(lambda: waits_with(""))
    await claude.handle("send", {"to": question, "text": "Red"})
    await turn


async def _called_there(shop, word):
    """The user names the Gems in the channel: its creature on the worker sleeps on."""
    await wait_until(lambda: not shop.far().agent.in_turn)
    began = shop.far().turn_status()["started_at"]
    await _calls(shop, word, "@Ruby what is new?", "Nothing.")
    rows = shop.far().agent.environment.shared_channels.get("news").history
    await wait_until(lambda: rows[-1].content == "Nothing.")
    assert rows[-1].sender_id == manager_id("gems", shop.life.ruby.id)
    await asyncio.sleep(0.1)
    assert shop.far().turn_status()["started_at"] == began


async def _calls(shop, word, text, answer):
    """The user writes ``text`` in the channel, and the Gems sends its answer there."""
    there = f"{word}/#news"
    shop.minds.gem = [call("kt_send", to=there, text=answer), "Told."]
    await calling.send(shop.cluster.service, [shop.life], word, "news", text)
    await wait_until(lambda: not shop.minds.gem, timeout=30, what=text)
    await wait_until(lambda: not shop.life.ruby.is_busy())


async def _machine_away(shop, word):
    """While the machine is away words wait, and nothing begins a second copy here."""
    async with shop.away():
        assert "helper on w1, which is away" in await shop.gem("kt_look")
        looked = await shop.gem("kt_look", at=word)
        assert "What was known last" in looked and "Work finished: 42." in looked
        said = await shop.gem("kt_change", action="interrupt", at=word)
        assert "w1, which is away now" in said, said
        shop.from_now()
        said = await shop.gem("kt_send", to=word, text="when you are back")
        assert "is on w1, which is away now. The message waits" in said, said
        assert "a message waits for it" in await shop.gem("kt_look")
        # Called into its channel, the Gems answers, and the user sees who has it later.
        await _calls(shop, word, "@Ruby and now?", "It is away.")
        rooms = await calling.rooms(shop.cluster.service, [shop.life])
        (called,) = rooms[word]["news"]["called"]
        assert (called["state"], called["machines"]) == ("held", ["w1"])
        shop.only_there(word)
        assert "when you are back" not in shop.said_to(shop.far())
    await wait_until(
        lambda: "when you are back" in shop.said_to(shop.far()), timeout=30
    )
    await shop.woken("Counting", "Work finished: 42.")
    shop.only_there(word)


async def _done_once_it_is_back(shop, word, helper):
    """Removing a creature and stopping are kept for the machine that is away."""
    args = f'{{"with": "{helper}", "name": "third"}}'.replace("\\", "\\\\")
    said = await shop.gem("kt_change", action="add_creature", at=word, args=args)
    assert "third has joined" in said, said
    async with shop.away():
        third = f"{word}/third"
        said = await shop.gem("kt_change", action="remove_creature", at=third)
        assert "w1" in said, said
        assert "third" not in await shop.gem("kt_look", at=word)
    await wait_until(
        lambda: [c.name for c in shop.there.list_creatures()] == ["helper"]
    )

    async with shop.away():
        said = await shop.gem("kt_change", action="stop", at=word)
        assert f"{word} stops on w1 once that is back" in said, said
        assert word not in await shop.gem("kt_look")
    await wait_until(lambda: shop.there.list_graphs() == [])
    assert "has it" in await shop.gem("kt_send", to=word, text="go on")
    shop.only_there(word)
    await wait_until(lambda: "go on" in shop.said_to(shop.far()))
    await wait_until(lambda: "Work finished: 42." in shop.said_to(shop.far()))


async def _handed_in_there(shop, word):
    """What is handed in for a yes the user decides; words from here stand on its card."""
    await shop.asks_before_tools(False)
    shop.from_now()
    await shop.gem("kt_send", to=f"{word}/helper", text="hand in the fix")
    woken = await shop.woken("Take the fix?")
    handed = re.search(r"hands in (\S+) for the user to decide", woken)[1]
    said = await shop.gem("kt_send", to=handed, text="It has no test yet")
    assert "The user decides this one" in said and "has your answer" not in said
    waiting = await shop.gem("kt_look", at="waiting")
    assert handed in waiting and "for the user to decide" in waiting
    assert "no test yet" not in shop.said_to(shop.far())


async def _cut_off_there(shop, word):
    """Who was at work when its machine ended is back and waits; that is told."""
    await shop.gem("kt_send", to=word, text="take your time")
    await wait_until(lambda: shop.far().turn_status()["state"] == "running")
    await shop.cluster.stop_worker("w1")
    shop.from_now()
    await shop.cluster.start_worker("w1")
    await shop.woken("helper was at work when KT ended on its machine")
    shop.from_now()
    await shop.gem("kt_send", to=word, text="go on now")
    await shop.woken("Work finished: 42.")
    assert "was at work" not in " ".join(shop.minds.read[shop._read :])


async def _resumed_there(shop, word):
    """What ended with its machine, or was stopped, is brought back there by words."""
    service = shop.cluster.service
    await shop.cluster.stop_worker("w1")
    await wait_until(lambda: "w1" not in service.connected_nodes())
    said = await shop.gem("kt_send", to=word, text="this one waits")
    assert "The message waits" in said, said
    shop.from_now()
    await shop.cluster.start_worker("w1")
    # It comes back by itself, with the words that waited; nobody is told that it ended.
    await wait_until(
        lambda: shop.there.list_creatures()
        and "this one waits" in shop.said_to(shop.far()),
        timeout=60,
        what="the words that waited",
    )
    await shop.woken("Work finished: 42.")
    assert "on its machine" not in " ".join(shop.minds.read[shop._read :])
    said = await shop.gem("kt_send", to=word, text="the second one")
    assert f"in {word}" in said, said
    shop.only_there(word)
    await wait_until(lambda: "the second one" in shop.said_to(shop.far()), timeout=30)
    talk = shop.said_to(shop.far())
    assert talk.index("this one waits") < talk.index("the second one")

    said = await shop.gem("kt_change", action="stop", at=word)
    assert "no longer runs" in said, said
    assert shop.there.list_graphs() == []
    shop.from_now()
    said = await shop.gem("kt_send", to=word, text="once more")
    assert "has it" in said, said
    shop.only_there(word)
    await shop.woken(word, "Work finished: 42.")
    await _cut_off_there(shop, word)

    # A question outlives the end of its session; the answer brings that back.
    await shop.asks_before_tools(False)
    assert _remarks(shop.far()) == {"Take the fix?": ["Ruby: It has no test yet"]}
    # Another program has the copy here open to write: what comes for it waits meanwhile.
    copy = FileLock(f"{shop.cluster.node.mirror.path_of(word)}.lock")
    copy.acquire()
    await shop.gem("kt_send", to=word, text="hand it in")
    await shop.woken("Take it in?")
    asyncio.get_running_loop().call_later(2, copy.release)
    await shop.gem("kt_change", action="stop", at=word)
    waiting = await shop.gem("kt_look", at="waiting")
    asked = re.search(rf"({word}/q_\S+) .*does not run.*Take it in", waiting)
    assert asked, waiting
    asked = asked[1]
    said = await shop.gem("kt_send", to=asked, text="With pleasure")
    assert "has your answer" in said, said
    shop.only_there(word)
    await wait_until(lambda: "With pleasure" in shop.said_to(shop.far()), timeout=30)
    waiting = await shop.gem("kt_look", at="waiting")
    [handed] = re.findall(r"q_\S+", waiting)

    # All that was said to it is there after the stops, and the user can still say yes.
    await shop.gem("kt_send", to=f"{word}/{handed}", text="Now it has one")
    assert _remarks(shop.far()) == {
        "Take the fix?": ["Ruby: It has no test yet", "Ruby: Now it has one"]
    }
    router = shop.far().agent.output_router
    assert router.submit_reply_with_status(UIReply(handed, "yes", {}))[0]
    await wait_until(lambda: '"Take the fix?"] yes' in shop.said_to(shop.far()))
    assert "Nobody waits" in await shop.gem("kt_look", at="waiting")
    assert "closed already" in await shop.gem(
        "kt_send", to=f"{word}/{handed}", text="?"
    )

    await shop.gem("kt_change", action="stop", at=word)
    await shop.cluster.stop_worker("w1")
    await wait_until(lambda: "w1" not in service.connected_nodes())
    said = await shop.gem("kt_send", to=word, text="are you there")
    assert f"{word} is on w1, which is away now" in said, said
    assert [g.graph_id for g in shop.here.list_graphs()] == [shop.life.ruby.session.id]


def _remarks(creature) -> dict[str, list[str]]:
    """What managers said to each open question, as a client that comes now gets it."""
    desk = creature.agent.output_router.widgets.questions
    return {
        event.payload["title"]: [f"{one['by']}: {one['text']}" for one in said]
        for event in desk.open_events()
        if (said := event.payload.get("said"))
    }


_RECIPE = """\
terrarium:
  name: pair
  creatures:
    - {name: first, base_config: ./crew}
    - {name: second, base_config: ./crew}
"""


async def test_managers_start_sessions_on_another_machine(
    tmp_path, _reset_inproc, monkeypatch  # noqa: F811
):
    """What they start there runs only there, in its folder, asks nobody, and is heard."""
    life, minds = new_life(tmp_path, monkeypatch, MONDAY)
    helper, there = str(tmp_path / "helper"), tmp_path / "there"
    there.mkdir()
    async with _worker_cluster(tmp_path, monkeypatch, "w1", "w2") as cluster:
        shop = _Shop(cluster, life, minds)
        await shop.open(helper)
        try:
            await _started_by_a_gems(shop, helper, there)
            await _started_without_a_default_model(shop, monkeypatch)
            await _started_from_outside(shop)
            await _team_started(shop, tmp_path / "pair", there)
            await _not_started(shop, there)
            await _of_a_limited_account(shop, helper, there)
        finally:
            await shop.close()
            close_session_index()


def _word(said: str) -> str:
    """The session that the answer of ``kt_start`` names."""
    assert " started with " in said and " on w1. " in said, said
    return re.search(r'(\S+) "[^"]+" started', said)[1]


async def _started_by_a_gems(shop, helper, there):
    looked = await shop.gem("kt_look", at="machines")
    assert looked.count("takes sessions of kt_start") == 2, looked
    shop.from_now()
    started = {"task": "count them", "title": "Counting", "machine": "w1"}
    said = await shop.gem("kt_start", **started, **{"with": helper, "project": there})
    word = _word(said)
    shop.only_there(word)
    creature = shop.far()
    await wait_until(lambda: "count them" in shop.said_to(creature))
    assert shop.folder_there() == there
    assert not creature.agent.plugins.is_enabled("permgate")
    await shop.woken("Counting", "Work finished: 42.")
    assert f'"Counting" in {there} on w1: ' in await shop.gem("kt_look")
    projects = await shop.gem("kt_look", at="projects")
    assert f"{there.name}: {there} on w1, 1 sessions" in projects
    assert f"[{there.name} on w1]" in await shop.gem("kt_look", at="recent")
    [seen] = [
        one
        for one in (await shop.claude.handle("who", {}))["sessions"]
        if one["title"] == "Counting"
    ]
    assert (seen["folder"], seen["machine"]) == (str(there), "w1")
    said = await shop.gem("kt_send", to=word, text="go on")
    assert "has it" in said, said
    await shop.gem("kt_change", action="stop", at=word)
    assert shop.there.list_graphs() == []


async def _started_without_a_default_model(shop, monkeypatch):
    """What a Gems starts or adds there gets its own model when nothing names one."""

    def nothing_chosen(*_args):
        raise LLMNotConfiguredError(NO_MODEL_CHOSEN)

    model = "openai/gpt-5.4-nano"
    shop.life.ruby.session.creature.agent.switch_model(model)
    with monkeypatch.context() as patch:
        patch.setattr(agent_init, "create_llm_provider", nothing_chosen)
        task = {"task": "count them", "title": "Lent", "machine": "w1"}
        word = _word(await shop.gem("kt_start", **task))
        args = json.dumps({"with": str(shop.life.folder / "helper"), "name": "second"})
        added = {"action": "add_creature", "at": word, "args": args}
        assert "second has joined" in await shop.gem("kt_change", **added)
    names = [one.agent.llm_identifier() for one in shop.there.list_creatures()]
    assert names == [model, model]
    await shop.gem("kt_change", action="stop", at=word)


async def _started_from_outside(shop):
    """An agent names no creature, and gets one that is made of KT's own files."""
    args = {"task": "look around", "title": "Looking", "machine": "w1"}
    done = await shop.claude.handle("call", {"tool": "kt_start", "args": args})
    word = _word(done["text"])
    shop.only_there(word)
    await wait_until(lambda: "look around" in shop.said_to(shop.far()))
    await shop.gem("kt_change", action="stop", at=word)


async def _team_started(shop, folder, there):
    (folder / "crew").mkdir(parents=True)
    (folder / "terrarium.yaml").write_text(_RECIPE, encoding="utf-8")
    config = CREATURE.format(name="crew")
    (folder / "crew" / "config.yaml").write_text(config, encoding="utf-8")
    started = {"task": "work together", "title": "Pair", "machine": "w1"}
    said = await shop.gem("kt_start", **started, **{"with": folder, "project": there})
    word = _word(said)
    shop.only_there(word)
    creatures = shop.there.list_creatures()
    assert {c.name for c in creatures} == {"first", "second"}
    assert not any(c.agent.plugins.is_enabled("permgate") for c in creatures)
    await shop.gem("kt_change", action="stop", at=word)


async def _not_started(shop, there):
    """A wrong place is told in words, and nothing runs anywhere."""
    task = {"task": "x", "title": "X"}
    said = await shop.gem("kt_start", **task, machine="attic")
    assert "attic is no machine" in said and "w1, w2" in said, said
    gone = there / "gone"
    said = await shop.gem("kt_start", **task, machine="w1", project=gone)
    assert "gone" in said, said
    said = await shop.gem("kt_start", **task, machine="w1", project="nothing")
    assert "no project 'nothing' on w1" in said, said
    async with shop.away():
        said = await shop.gem("kt_start", **task, machine="w1")
        assert "w1 is away now. Others that can take it: w2" in said, said
    assert shop.there.list_graphs() == []
    home = {shop.life.ruby.session.id}
    assert {g.graph_id for g in shop.here.list_graphs()} == home


async def _of_a_limited_account(shop, helper, there):
    """Only machines with a folder of the account take one, and it works in that folder."""
    folders = {"w1": OpenFolders((str(there),))}
    limited = CommandAuthority("user:2", folders=folders)
    messages = shop.cluster.service.messages
    before, messages.renew = messages.renew, lambda _authority: limited
    try:
        looked = await shop.gem("kt_look", at="machines")
        assert looked.count("takes sessions of kt_start") == 1, looked
        task = {"task": "x", "title": "X", "with": helper}
        said = await shop.gem("kt_start", **task, machine="w2")
        assert "w2 is no machine" in said, said
        outside = there.parent / "jewel"
        said = await shop.gem("kt_start", **task, machine="w1", project=outside)
        assert "our account cannot use this folder" in said, said
        assert shop.there.list_graphs() == []
        word = _word(await shop.gem("kt_start", **task, machine="w1"))
        assert shop.folder_there() == there
        await shop.gem("kt_change", action="stop", at=word)
    finally:
        messages.renew = before
