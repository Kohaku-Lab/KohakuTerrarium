"""``studio/symbionts/host.py`` and ``symbiont.py``: coming, going, and what is kept."""

import asyncio

import pytest

from kohakuterrarium.errors import ConflictError, InvalidRequestError, NotFoundError
from kohakuterrarium.studio.manage import letters
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.symbionts.host import SymbiontHost
from kohakuterrarium.studio.symbionts.record import SymbiontFolder
from kohakuterrarium.studio.symbionts.symbiont import AWAY_AFTER, SymbiontGoneError

from tests.helpers.managers.gem_life import MONDAY, new_life
from tests.helpers.waiting import wait_until


@pytest.fixture
async def life(tmp_path, monkeypatch):
    life, _minds = new_life(tmp_path, monkeypatch, MONDAY)
    await life.begin()
    yield life
    await life.end()
    close_session_index()


@pytest.fixture
async def host(life):
    host = _host(life)
    await host.start()
    yield host
    await host.stop()


def _host(life):
    reach = Reach(session_dir=life.folder / "sessions")
    return SymbiontHost(life.service, reach, life.clock)


async def _pass(life, one, seconds):
    """Let time pass until the news of its sessions is read."""
    await life.clock.advance(seconds, lambda: asyncio.sleep(0.05))


async def _news(one, cursor, timeout=0.0):
    answer = await one.handle("wait", {"cursor": cursor, "timeout": timeout})
    return answer["messages"]


async def test_silence_hides_it_and_the_next_word_brings_it_back(life, host):
    one = await host.seat("guest_1", "claude")
    cursor = one.cursor()
    assert letters.names(life.engine) == ["claude"]
    creature = await life.creature("helper", "Mine")
    await one.handle("listen", {"channel": "Mine", "on": True})
    await _pass(life, one, AWAY_AFTER + 1)
    assert not one.is_here and letters.names(life.engine) == []
    assert not letters.deliver(life.engine, creature, "claude", "hello")
    # What happens meanwhile is kept for it.
    await creature.agent.run("hello")
    await _pass(life, one, 5)
    await one.user_says("are you there?")
    ended, asked = await _news(one, cursor)
    assert "has finished its turn: All done." in ended["text"]
    assert (asked["from"], asked["text"]) == ("user", "are you there?")
    assert one.is_here and letters.deliver(life.engine, creature, "claude", "hello")


async def test_who_waits_is_here_however_long(life, host):
    one = await host.seat("guest_1", "claude")
    waiting = asyncio.create_task(_news(one, one.cursor(), 20))
    await wait_until(lambda: one.is_waiting)
    await _pass(life, one, AWAY_AFTER * 2)
    assert one.is_here
    await host.dismiss("guest_1")
    with pytest.raises(SymbiontGoneError):
        await waiting


async def test_names_are_told_apart(life, host, tmp_path):
    await life.host.create({"name": "Ruby", "creature": str(tmp_path / "jewel")})
    names = [
        (await host.seat(f"guest_{n}", wanted)).name
        for n, wanted in enumerate(("claude", "claude", "Ruby", "my agent"))
    ]
    assert names == ["claude", "claude_2", "Ruby_2", "my-agent"]
    with pytest.raises(ConflictError, match="Claude"):
        await life.host.create({"name": "Claude", "creature": str(tmp_path / "jewel")})
    one = host.get("guest_0")
    await one.handle("send", {"to": "claude_2", "text": "hello"})
    (heard,) = await _news(host.get("guest_1"), {"seq": 0})
    assert (heard["from"], heard["text"]) == ("claude", "hello")


def _disk_full(*_args):
    raise OSError("No space left on device")


async def test_list_and_record_survive_a_restart(life, host, monkeypatch):
    one = await host.seat("guest_1", "claude")
    await one.handle("call", {"tool": "kt_work", "args": {"what": "tidy up"}})
    failed = await one.handle(
        "call", {"tool": "kt_work", "args": {"what": "x", "wake": "in 5m"}}
    )
    assert failed["failed"]
    cursor = one.cursor()
    await one.user_says("hi")
    # Another server of the same account cannot serve it at the same time.
    other = _host(life)
    await other.start()
    assert other.seated() == []
    with pytest.raises(ConflictError, match="Another KT"):
        await other.seat("guest_1", "claude")
    await other.stop()
    # Fault: one that was not saved at its end stayed out of the next server.
    with monkeypatch.context() as full:
        full.setattr(SymbiontFolder, "save", _disk_full)
        await host.stop()

    again = _host(life)
    await again.start()
    (one,) = again.seated()
    assert [item.what for item in one.folder.work] == ["tidy up"]
    assert [m["text"] for m in await _news(one, cursor)] == ["hi"]
    # Who left is only a record, also after the next start.
    await again.dismiss("guest_1")
    with pytest.raises(ConflictError):
        again.get("guest_1")
    await again.stop()
    last = _host(life)
    await last.start()
    assert last.seated() == [] and last.find("guest_1")[1].name == "claude"
    assert (await last.seat("guest_2", "claude")).name == "claude"
    await last.forget("guest_1")
    with pytest.raises(NotFoundError):
        last.find("guest_1")
    await last.stop()


async def test_what_the_user_stops_is_told_but_wakes_nobody(life, host):
    one = await host.seat("guest_1", "claude")
    creature = await life.creature("helper", "Mine")
    entry = {"what": "look", "session": "Mine"}
    await one.handle("call", {"tool": "kt_work", "args": entry})
    cursor = one.cursor()
    await lifecycle.stop_session(life.service, creature.graph_id)
    await _pass(life, one, 5)
    assert await _news(one, cursor, 0.05) == []
    (stopped,) = await _news(one, cursor)
    assert stopped["text"] == "was stopped by the user"
    assert one.folder.work.get("g1").state == "stopped_by_user"


async def test_an_approval_is_found_by_its_creature(life, host):
    one = await host.seat("guest_1", "claude")
    first = await life.creature("helper", "One")
    second = await life.creature("helper", "Two")
    await life.engine.connect(first.creature_id, second.creature_id, channel="talk")
    session = life.file_of(first)
    with pytest.raises(NotFoundError, match="Nobody waits"):
        await one.handle("decide", {"to": session, "allow": True})
    for name in ("One", "Two"):
        await one.handle("send", {"to": f"{session}/{name}", "text": "change the file"})
    for creature in (first, second):
        await wait_until(
            lambda c=creature: (c.turn_status() or {}).get("state") == "waiting"
        )
    with pytest.raises(InvalidRequestError, match=f"{session}/One, {session}/Two"):
        await one.handle("decide", {"to": session, "allow": False})
    said = await one.handle("decide", {"to": f"{session}/Two", "allow": False})
    assert said["text"] == f"write of {session}/Two is denied."
    await wait_until(lambda: second.turn_status()["state"] == "completed")
    assert first.turn_status()["state"] == "waiting"
    await one.handle("decide", {"to": session, "allow": False})


async def test_a_gem_never_sees_or_gives_an_approval(life, host, tmp_path):
    creature = await life.creature("helper", "Mine")
    one = await host.seat("guest_1", "claude")
    await one.handle("send", {"to": "Mine", "text": "change the file"})
    await wait_until(lambda: (creature.turn_status() or {}).get("state") == "waiting")
    ruby = await life.host.create({"name": "Ruby", "creature": str(tmp_path / "jewel")})
    seen = await ruby.desk.call("kt_look", {"at": "waiting"})
    assert seen.text == "Nobody waits for an answer."
    asked = creature.turn_status()["ask"]["id"]
    refused = await ruby.desk.call("kt_send", {"to": asked, "text": "allow_once"})
    assert refused.failed and "for the user to give" in refused.text
    seen = await one.handle("call", {"tool": "kt_look", "args": {"at": "waiting"}})
    assert "waits for approval of write" in seen["text"]


async def test_requests_that_make_no_sense(host):
    one = await host.seat("guest_1", "claude")
    for verb, body in (
        ("fly", {}),
        ("wait", {}),
        ("send", {"to": "", "text": "x"}),
        ("send", {"to": "user", "text": " "}),
        ("send", {"to": "nowhere", "text": "x"}),
        ("send", {"to": "x", "text": "", "ask": True}),
        ("call", {"tool": "kt_work", "args": "x"}),
        ("read", {"at": "nowhere"}),
    ):
        with pytest.raises(InvalidRequestError):
            await one.handle(verb, body)
    with pytest.raises(NotFoundError):
        await one.handle("listen", {"channel": "nowhere", "on": True})
    with pytest.raises(InvalidRequestError):
        await one.user_says("  ")
