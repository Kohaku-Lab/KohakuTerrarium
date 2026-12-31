"""``studio/gems/host/gem.py``, ``session.py`` and ``turn.py``: odd moments of a life."""

import asyncio
import os
import re
import shutil
import sqlite3
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.tools.gate import visible_tool_names
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.session.pearls.read import list_pearls
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.gems.book.told import HEAD
from kohakuterrarium.studio.gems.host import session as gem_session
from kohakuterrarium.studio.gems.host.desk import Desk
from kohakuterrarium.studio.gems.rhythm.plan import GIVEN
from kohakuterrarium.studio.identity.ui_prefs import save_prefs
from kohakuterrarium.studio.manage import letters
from kohakuterrarium.studio.manage.catalog import OWN_KIND
from kohakuterrarium.studio.manage.manage import Manage
from kohakuterrarium.studio.manage.unattended import started_by
from kohakuterrarium.studio.node.attach.event_stream import StreamOutput
from kohakuterrarium.studio.sessions.creature.chat import history
from kohakuterrarium.studio.sessions.live.registry import live_sessions
from kohakuterrarium.studio.sessions.live.tracking import mark_live
from kohakuterrarium.studio.sessions.module_defaults import session_defaults
from kohakuterrarium.studio.sessions.summary import writer
from kohakuterrarium.studio.sessions.summary.tracking import hook_of
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.terminal.ktui.format import trigger_line
from kohakuterrarium.terrarium.guest.seat import take_seat
from kohakuterrarium.terrarium.service.direct import question_of, send_direct
from kohakuterrarium.utils.file.entry_log import EntryLog
from kohakuterrarium.utils.file.scope import FolderScope
from kohakuterrarium.utils.limits import Limits
from kohakuterrarium.utils.saved_sessions import any_saved_session
from kohakuterrarium.utils.wording.language import prefer

from tests.helpers.managers.gem_life import DAY, HOUR, IN_ITS_PROMPT, call
from tests.helpers.waiting import wait_until
from tests.unit._fakes.package_backend import (
    install_harness_package,
    kt_home,  # noqa: F401
)


async def _own(ruby) -> list[str]:
    return [view.id for view in await ruby.watcher.own_sessions()]


async def test_the_gem_of_kt_makes_a_page_while_nobody_looks(life):
    await life.host.create({"name": "Ruby", "settings": {"timezone": "UTC"}})
    await life.settled()
    agent = life.ruby.session.creature.agent
    assert "canvas" in visible_tool_names(agent.registry, agent._visible_catalog())
    page = {"action": "make", "kind": "page", "title": "Week", "content": "<p>3 done"}
    job = await agent.executor.submit("canvas", page)
    result = await agent.executor.wait_for(job)
    assert result.error is None and "nobody is looking" in result.output
    (pearl,) = list_pearls(agent.session_store, agent.config.name)
    assert (pearl["kind"], pearl["title"]) == ("page", "Week")


async def test_the_talk_of_others_in_a_channel_does_not_wake_it(life, ruby):
    """Fault: a Gems that listens to a team began a turn for whatever was said there,
    also while it rested, or lost what it was not woken for."""
    engine, gem = life.engine, ruby.session.creature
    folder = str(life.folder / "helper")
    others = [
        await engine.add_creature(folder, name=name, graph=gem.graph_id)
        for name in ("ann", "ben")
    ]
    now = {"quiet_seconds": 0, "messages": 1, "pause_seconds": 0}
    await engine.add_channel(gem.graph_id, "yard", attention=now)
    for one, other in ((gem, others[0]), (others[0], others[1]), (others[1], gem)):
        await engine.connect(one, other, channel="yard")
    yard = engine.environment(gem.graph_id).shared_channels.get("yard")

    async def unread_after(text, sender=None):
        """What the Gems still has to read when nobody works any more."""
        who = (sender.name, sender.creature_id) if sender else ("human", None)
        await yard.send(ChannelMessage(sender=who[0], sender_id=who[1], content=text))
        await life.settled()
        waits = [e["preview"] for e in gem.agent.waiting_events if e.get("later")]
        return re.findall(r"M\d+", " ".join(waits))

    assert await unread_after("M1") == ["M1"]
    assert await unread_after("M2", others[0]) == ["M1", "M2"]
    assert await unread_after("M3 @Ruby") == []

    await ruby.rest()
    assert await unread_after("M4") == ["M4"]
    assert await unread_after("M5", others[0]) == ["M4", "M5"]
    assert ruby.gem.state.rest_until is not None
    assert await unread_after("M6 @ruby", others[0]) == []

    # Its next wake takes along what waited.
    assert await unread_after("M7") == ["M7"]
    ruby.wake_now()
    await life.settled()
    assert await unread_after("M8 @ann") == ["M8"]


async def test_its_chat_says_why_it_woke(life, ruby):
    agent, frames = ruby.session.creature.agent, asyncio.Queue()
    agent.output_router.add_secondary(StreamOutput("web", frames))
    ruby.wake_now()
    await life.settled()
    live = [frames.get_nowait() for _ in range(frames.qsize())]
    (shown,) = [f for f in live if f.get("activity_type") == "trigger_fired"]
    logged = [e for _, e in agent.session_store.get_all_events() if e.get("notice")]
    asked = [{"kind": "asked", "text": ""}]
    assert shown["why"] == logged[-1]["notice"]["why"] == asked
    prefer("zh-TW")
    try:
        assert trigger_line(shown, "gem") == "⚡ 醒來：你叫醒了它"
    finally:
        prefer(None)


async def test_a_gem_before_setup_leaves_its_questions_open(
    life, ruby, tmp_path, monkeypatch
):
    folder = tmp_path / "saved"
    folder.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(folder))
    shutil.copy(ruby.gem.state.session_path, folder)
    assert any_saved_session()
    assert SetupFlow().needed()
    assert approvals.asks() and not approvals.answered()
    assert session_defaults(watched=True)["plugin"]["permgate"]["enabled"] is True


async def _hang(life, ruby):
    """Wake it into a turn that does not end by itself."""
    life.minds.hold = asyncio.Event()
    ruby.wake_now()
    await wait_until(lambda: ruby.session.creature.agent.in_turn)


async def test_a_wake_asked_for_in_a_talk_begins_when_that_ends(life, ruby):
    start, agent = life.clock.now(), ruby.session.creature.agent
    life.minds.hold = asyncio.Event()
    talk = asyncio.create_task(agent.inject_input("hello", source="chat"))
    await wait_until(lambda: life.minds.held)
    ruby.wake_now()
    await asyncio.sleep(0.05)
    assert life.wakes(start) == [] and ruby.gem.state.open_wake is None
    assert ruby.state() == "working"
    life.minds.release()
    await talk
    await life.settled()
    (wake,) = life.wakes(start)
    assert wake["reasons"] == ["the user woke you"]
    assert life.clock.now() == start, "no time had to pass"


async def test_a_turn_without_end_is_stopped_and_tried_again(life, ruby):
    start = life.clock.now()
    await _hang(life, ruby)
    limit = ruby.gem.settings.longest_turn_hours * HOUR
    # The lid of the laptop is closed for a night and a day.
    life.clock.sleep(2 * limit)
    ruby._changed.set()
    await asyncio.sleep(0.1)
    assert ruby.state() == "working" and life.wakes(start) == []
    life.clock._now += limit
    ruby._changed.set()
    await wait_until(lambda: ruby.gem.state.last_end >= start + 3 * limit)
    life.minds.release()
    await life.pass_time(6 * 60)
    stopped, again = life.wakes(start)
    assert (stopped["outcome"], again["outcome"]) == ("failed", "done")
    assert "took too long" in stopped["error"]


async def test_a_clock_that_was_ahead_neither_stops_nor_silences_it(life, ruby):
    right = life.clock.now()
    await _hang(life, ruby)
    life.clock.set(right + 300 * DAY)
    ruby._changed.set()
    await asyncio.sleep(0.1)
    assert ruby.state() == "working", "its turn took no time"
    life.minds.release()
    await life.settled()
    await ruby.rest()
    assert ruby.state() == "resting"
    life.clock.set(right + HOUR)
    await life.settled()
    assert ruby.state() == "resting"
    await life.pass_time(DAY)
    assert [w for w in life.wakes(right + HOUR) if w["ended"] < right + 2 * DAY]


@pytest.mark.parametrize("killed", [False, True])
async def test_no_time_of_a_night_is_left_out(life, ruby, killed):
    """Fault: times on the clock shortly before midnight took the first one after it along."""
    slots = [f"{hour:02}:20" for hour in range(24)]
    ruby.change(lambda: setattr(ruby.gem.settings, "slots", slots))
    midnight = life.clock.now() + 14 * HOUR
    midnight -= midnight % DAY
    await life.pass_time(midnight + 60 - life.clock.now())
    if killed:
        await life.end()
        life.clock.set(midnight + 180)
        await life.begin()
        await life.settled()
    await life.pass_time(3 * HOUR)
    night = life.wakes(midnight - 3 * HOUR)
    at = [round((w["started"] - midnight) / 60) for w in night]
    assert at == [-160, -100, -40, 20, 80, 140]
    assert [n for n, w in enumerate(night) if "morning" in str(w["reasons"])] == [3]


async def test_rest_interrupts_and_only_the_user_wakes_it(life, ruby):
    await _hang(life, ruby)
    resting = asyncio.create_task(ruby.rest())
    await wait_until(lambda: ruby.gem.state.open_wake is None)
    life.minds.release()
    await resting
    await life.settled()
    assert ruby.state() == "resting"
    start = life.clock.now() + 1
    ruby.hear({"kind": "message", "wake": True, "title": "", "text": "x"} | WHO)
    await life.pass_time(HOUR)
    assert life.wakes(start) == []
    ruby.wake_now()
    await life.settled()
    assert life.wakes(start)[0]["reasons"][0] == "the user woke you"
    assert ruby.state() == "waiting"
    await ruby.rest()
    await ruby.rest(end=True)
    assert ruby.state() == "waiting"


async def _wait_for_a_sub_agent(life, ruby) -> None:
    """Wake it into a turn whose sub-agent goes on after it."""
    life.minds.others_hold = asyncio.Event()
    life.minds.gem = [call("explore", "look around"), "It is all fine."]
    ruby.wake_now()
    agent = ruby.session.creature.agent
    await wait_until(lambda: agent.awaited_background and not agent.in_turn)


@pytest.mark.parametrize("why", ["asked", "news", "daily time", "too long"])
async def test_a_wake_waits_for_its_sub_agent_until_something_calls(life, ruby, why):
    start = life.clock.now()
    await _wait_for_a_sub_agent(life, ruby)
    life.clock._now += 60
    ruby._changed.set()
    await asyncio.sleep(0.05)
    assert life.wakes(start) == [], "it goes on"
    match why:
        case "asked":
            ruby.wake_now()
        case "news":
            ruby.hear({"kind": "message", "wake": True, "title": "", "text": "x"} | WHO)
        case "daily time":
            life.clock._now += 12 * HOUR
            ruby._changed.set()
        case "too long":
            ruby.gem.settings.longest_turn_hours = 0.01
            ruby._changed.set()
    await wait_until(lambda: life.wakes(start))
    if why != "too long":
        await wait_until(lambda: ruby.gem.state.open_wake is not None)
    assert ruby.session.creature.agent.awaited_background, "nobody stopped it"
    life.minds.others_hold.set()
    await life.settled()
    wakes = life.wakes(start)
    assert [wake["outcome"] for wake in wakes] == ["done"] * (1 + (why != "too long"))


async def test_a_rest_ends_a_wake_that_waits_for_its_sub_agent(life, ruby):
    start = life.clock.now()
    await _wait_for_a_sub_agent(life, ruby)
    await asyncio.wait_for(ruby.rest(), 30)
    assert len(life.wakes(start)) == 1 and ruby.state() == "resting"
    life.minds.others_hold.set()
    await life.settled()


async def test_what_the_user_gives_it_wakes_it_once_but_not_out_of_a_rest(life, ruby):
    start = life.clock.now() + 1
    await life.pass_time(30)
    await ruby.set_work(None, {"what": "fix the typo"})
    await life.pass_time(40)
    dropped = await ruby.set_work(None, {"what": "never mind"})
    await ruby.set_work(None, {"what": "name the pages"})
    ruby.change(lambda: ruby.folder.work.remove(dropped.id))
    await life.pass_time(50)
    assert life.wakes(start) == []
    await life.pass_time(HOUR)
    (wake,) = life.wakes(start)
    # What it answers to the user is not "found nothing".
    assert (wake["reasons"], wake["did"], wake["nothing"]) == ([GIVEN], [], False)
    assert "fix the typo" in life.minds.read[-1]
    assert "name the pages" in life.minds.read[-1]

    # During a wake, which has read the list before.
    await _hang(life, ruby)
    life.clock._now += 5
    await ruby.set_work(None, {"what": "one more"})
    before = life.clock.now()
    life.minds.release()
    await life.pass_time(2 * 60)
    assert [w["reasons"] for w in life.wakes(before)] == [[GIVEN]]

    await ruby.rest()
    resting = life.clock.now()
    await ruby.set_work(None, {"what": "for tomorrow"})
    await life.pass_time(HOUR)
    assert life.wakes(resting) == []
    await life.pass_time(DAY)
    assert GIVEN in life.wakes(resting)[0]["reasons"]


@pytest.mark.parametrize("restart", [False, True], ids=["running", "restarted"])
@pytest.mark.parametrize("opening", ["not yet", "opening"])
async def test_a_rest_stops_a_wake_that_has_only_begun(life, ruby, opening, restart):
    read = len(life.minds.read)
    agent = ruby.session.creature.agent
    ruby.hear({"kind": "message", "wake": True, "title": "", "text": "help"} | WHO)
    ruby.wake_now()
    while ruby._wake_task is None:
        await asyncio.sleep(0)
    while opening == "opening" and not agent.in_turn:
        await asyncio.sleep(0)
    await asyncio.wait_for(ruby.rest(), 30)
    await life.settled()
    assert life.minds.read[read:] == [], "its model was never asked"
    assert life.wakes()[-1]["outcome"] == "interrupted"
    assert ruby.state() == "resting"
    if restart:
        await life.end()
        await life.begin()
    life.ruby.wake_now()
    await life.settled()
    assert life.minds.given.count('> "help"') == 1, "neither lost nor told twice"


def _disk_full(*_args):
    raise OSError("No space left on device")


async def test_what_it_sent_in_a_wake_that_a_crash_ended_is_in_the_diary(
    life, ruby, monkeypatch
):
    ruby.desk.tell("From an earlier wake.", [])
    life.clock._now += 60
    await _hang(life, ruby)
    ruby.desk.tell("The dentist moved to 17:00.", [])
    # Nobody wrote down what it did when its process ended.
    gem = ruby.folder.path / "gem.json"
    left = gem.read_bytes()
    await life.end()
    gem.write_bytes(left)
    life.minds.release()
    # Fault: one that could not write that down at its start never lived again.
    with monkeypatch.context() as full:
        full.setattr(EntryLog, "append", _disk_full)
        await life.begin()
        assert life.host.living() == []
    await life.host.tend()
    cut = [one for one in life.wakes() if one["outcome"] == "failed"][-1]
    assert [one["text"] for one in cut["did"]] == ["The dentist moved to 17:00."]


WHO = {"session": "s", "creature": "Friend", "path": ""}


async def test_news_of_a_failed_wake_is_told_again_but_does_not_hurry(life, ruby):
    life.minds.down = True
    start = life.clock.now()
    ruby.hear({"kind": "message", "wake": True, "title": "", "text": "help"} | WHO)
    await life.settled()
    await life.pass_time(60)
    assert len(life.wakes(start)) == 1
    life.minds.down = False
    await life.pass_time(5 * 60)
    assert len(life.wakes(start)) == 2
    assert 'Friend writes to you > "help"' in life.minds.read[-1]
    await life.pass_time(HOUR)
    assert len(life.wakes(start)) == 2


async def _wake(life) -> dict:
    """Wake it now; what the diary says of that."""
    life.ruby.wake_now()
    await life.settled()
    return life.wakes()[-1]


@pytest.mark.parametrize(
    "fault",
    [
        PermissionError(13, "in use by another program"),
        OSError(28, "No space left on device"),
        sqlite3.OperationalError("database is locked"),
    ],
    ids=["held", "full", "busy"],
)
async def test_a_file_that_cannot_be_opened_now_is_no_lost_past(
    life, ruby, monkeypatch, fault
):
    async def refuse(*_args, **_options):
        raise fault

    own_file = ruby.gem.state.session_path
    await ruby.session.reload()
    with monkeypatch.context() as held:
        held.setattr(gem_session, "resume_session", refuse)
        for _ in range(6):
            wake = await _wake(life)
            assert wake["outcome"] == "failed" and str(fault) in wake["error"]
    wake = await _wake(life)
    assert wake["outcome"] == "done" and "new_session" not in wake
    assert ruby.gem.state.session_path == own_file


async def test_only_a_damaged_file_ends_its_conversation_after_some_tries(life, ruby):
    own_file = Path(ruby.gem.state.session_path)
    await ruby.session.reload()
    for file in own_file.parent.glob(f"{own_file.name}*"):
        file.write_bytes(b"no session " * 500)
    for _ in range(3):
        wake = await _wake(life)
        assert wake["outcome"] == "failed" and wake["error"]
        assert ruby.gem.state.session_path == str(own_file)
    wake = await _wake(life)
    assert wake["outcome"] == "done" and wake["new_session"]
    assert "Your earlier conversation is lost" in life.minds.read[-1]
    assert ruby.gem.state.session_path != str(own_file)


async def test_without_its_folder_it_goes_on_in_another_one(life, tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    await life.host.create(
        {
            "name": "Ruby",
            "creature": str(tmp_path / "jewel"),
            "looks_after": [str(project)],
        }
    )
    await life.settled()
    own_file = life.ruby.gem.state.session_path
    await life.ruby.session.reload()
    project.rename(tmp_path / "away")
    assert [(await _wake(life))["outcome"] for _ in range(3)] == ["failed"] * 3
    wake = await _wake(life)
    assert wake["outcome"] == "done" and "new_session" not in wake
    assert life.ruby.gem.state.session_path == own_file


async def test_a_wake_outlasts_a_silent_service(life, ruby):
    """The time without an answer is none of the longest time a turn may take."""
    ruby.session.creature.agent.outage.own = {"tries": 0}
    ruby.gem.settings.longest_turn_hours = 1
    life.minds.silent = True
    start = life.clock.now()
    ruby.wake_now()
    await life.pass_time(5 * HOUR)
    assert ruby.state() == "working" and life.wakes(start) == []
    life.minds.silent = False
    await life.pass_time(15 * 60)
    (wake,) = life.wakes(start)
    assert wake["outcome"] == "done" and wake["ended"] - start > 5 * HOUR


async def test_who_writes_to_it_has_seen_what_rang(life, ruby):
    """Results that wait for the night's end stay new; a creature's letter opens none."""
    results, creature = ruby.folder.results, ruby.session.creature
    for text in ("one", "two", "three"):
        await ruby.desk.call("kt_send", {"to": "user", "text": text})
    ruby.gem.settings.quiet_from, ruby.gem.settings.quiet_to = "00:00", "23:59"
    await ruby.desk.call("kt_send", {"to": "user", "text": "for later"})
    ruby.gem.settings.quiet_from = ruby.gem.settings.quiet_to = "00:00"
    send_direct(creature, "help me", sender="helper", kind="group_send")
    await life.settled()
    assert not any(one["opened"] for one in results)
    await creature.agent.run("thank you")
    assert [bool(one["opened"]) for one in results] == [True, True, True, False]
    await ruby.desk.call("kt_send", {"to": "user", "text": "four"})
    assert results.newest(1)[0]["ring_at"] == life.clock.now()


async def test_what_the_user_gave_it_is_answered_at_once(life, ruby):
    for text in ("one", "two", "three"):
        await ruby.desk.call("kt_send", {"to": "user", "text": text})
    life.minds.gem[:] = [call("kt_send", to="user", text="It is fixed."), "Done."]
    await ruby.set_work(None, {"what": "fix the typo"})
    await life.pass_time(3 * 60)
    (told,) = ruby.folder.results.newest(1)
    assert told["text"] == "It is fixed." and told["ring_at"] <= life.clock.now()


async def test_an_unknown_creature_is_said_and_can_be_corrected(life):
    gem = await life.host.create({"name": "Opal", "creature": "nobody"})
    await life.settled()
    assert "no creature or team 'nobody'" in gem.gem.state.error
    await life.host.change("opal", {"creature": str(life.folder / "jewel")})
    gem.wake_now()
    await life.settled()
    assert gem.gem.state.error == "" and gem.session.id


async def test_a_gem_may_be_an_agent_that_keeps_its_own_conversation(kt_home, life):
    install_harness_package(kt_home, name="fakeh", creature_class="FakeHarness")
    gem = await life.host.create(
        {"name": "Opal", "creature": str(life.folder / "jewel"), "model": "fakeh/h-1"}
    )
    await life.settled()
    assert type(gem.session.creature.agent).__name__ == "FakeHarness"
    assert gem.gem.state.error == ""


async def test_its_own_question_is_closed_too(life, ruby):
    life.minds.gem = [call("ask", title="May I?", wait=True), "I decided myself."]
    ruby.wake_now()
    await life.pass_time(31 * 60)
    assert life.wakes()[-1]["outcome"] == "done"


async def test_a_card_rings_once_until_it_is_answered(life, ruby):
    """Else each new version of what waits for the user is one more message."""
    start, desk = life.clock.now(), ruby.session.creature.agent.output_router.widgets

    async def wakes_and(*calls):
        life.minds.gem = [*calls, "It waits."]
        ruby.wake_now()
        await life.settled()
        await life.pass_time(60)
        return [r["text"] for r in ruby.folder.results.newest(9)]

    card = {"title": "Merge it?", "yes": "It is in main.", "then": ["git merge x"]}
    (told,) = await wakes_and(call("ask", **card, text="It is ready."))
    assert told == "Merge it?\n\nIt is ready."
    (question,) = desk.questions.open_events()
    name = question.payload["question_id"]
    told = await wakes_and(call("ask", id=name, **card, text="It fits main again."))
    assert told == ["Merge it?\n\nIt fits main again."]

    (question,) = desk.questions.open_events()
    life.minds.gem = ["I change it."]
    ruby.session.creature.agent.output_router.submit_reply(
        UIReply(question.id, "submit", {"text": "smaller, please"})
    )
    await life.settled()
    told = await wakes_and(call("ask", id=name, **card, text="It is smaller."))
    assert told == ["Merge it?\n\nIt is smaller.", "Merge it?\n\nIt fits main again."]
    asked = [[d["do"] for d in wake["did"]] for wake in life.wakes(start)]
    assert asked == [["asked"], [], ["asked"]]


async def test_a_wake_that_only_tidies_its_list_found_nothing(life, ruby):
    """The first one speaks to its user, also when it found nothing."""
    for says in ({"what": "the tests"}, {"item": "g1", "note": "still red"}):
        life.minds.gem = [call("kt_work", **says), "Noted."]
        ruby.wake_now()
        await life.settled()
        await life.pass_time(60)
    assert [wake["nothing"] for wake in life.wakes()] == [False, False, True]
    assert (life.wakes()[0]["said"], life.wakes()[0]["did"]) == ("Nothing to do.", [])


async def test_one_of_an_earlier_kt_goes_on_with_the_prompt_of_now(life, monkeypatch):
    """In the place of the old one, which told it another life."""
    kind = {"name": "Opal", "creature": str(life.folder / "jewel")}
    with monkeypatch.context() as earlier:
        earlier.setattr(Desk, "prompt", lambda desk: f"{IN_ITS_PROMPT}: a labourer")
        opal = await life.host.create(kind)
        await life.settled()
        assert "a labourer" in life.minds.prompts[-1]
        opal.gem.state.prompt_form = 1
        await life.end()
    await life.begin()
    opal = life.host.get("opal")
    opal.wake_now()
    await life.settled()
    assert "a labourer" not in life.minds.given
    assert opal.desk.prompt() in life.minds.prompts[-1]


async def test_it_is_told_the_language_of_the_page_of_its_user(life, ruby):
    """Else a small model writes English to everybody, as its instructions are."""
    save_prefs({"kt-locale": "ja"})
    ruby.wake_now()
    await life.settled()
    assert "in Japanese" in str(life.minds.read[-1])


async def test_a_letter_goes_into_the_turn_it_is_in(life, ruby):
    start = life.clock.now()
    creature = await life.creature("helper", "Mine")
    await _hang(life, ruby)
    assert letters.deliver(life.engine, creature, "Ruby", "help me")
    await wait_until(lambda: ruby.gem.state.news_handed)
    life.minds.release()
    await life.settled()
    assert f"[direct from Mine ({life.file_of(creature)})] help me" in str(
        life.minds.read
    )
    await life.pass_time(HOUR)
    (wake,) = life.wakes(start)
    assert wake["reasons"][-1] == "a creature wrote to you meanwhile"
    assert not wake["nothing"], "who wrote has been read"


async def test_a_session_it_stops_itself_was_not_stopped_by_its_user(life, ruby):
    creature = await life.creature("helper", "Mine")
    name = life.file_of(creature)
    life.minds.gem = [
        call("kt_work", what="a check", session=name),
        call("kt_change", action="stop", at=name)
        + "\n"
        + call("kt_work", item="g1", note="checked"),
        "Done.",
    ]
    ruby.wake_now()
    await life.settled()
    await life.pass_time(120)
    assert not life.members(creature.graph_id)
    assert ruby.folder.work.get("g1").state == "open"


async def test_what_other_gems_write_is_read_together_at_the_next_wake(life, ruby):
    start = life.clock.now()
    await _hang(life, ruby)
    await wait_until(lambda: life.minds.held)
    for name in ("Opal", "Jade"):
        assert letters.write(life.engine, "Ruby", name, f"I am {name}")
    life.minds.release()
    await life.settled()
    letters.write(life.engine, "Ruby", "Opal", "one thing more")
    await life.settled()
    assert len(life.wakes(start)) == 1 and "I am" not in str(life.minds.read)
    await life.pass_time(60)
    assert len(life.wakes(start)) == 2
    for text in ("I am Opal", "I am Jade", "one thing more"):
        assert text in life.minds.read[-1]


class _Gate(BasePlugin):
    """Holds a turn that is opening until ``open`` is set."""

    name = "gate"

    def __init__(self):
        super().__init__()
        self.reached, self.open = asyncio.Event(), asyncio.Event()

    async def on_event(self, event):
        self.reached.set()
        await self.open.wait()


@pytest.mark.parametrize("comes", ["as the turn opens", "while it thinks"])
@pytest.mark.parametrize("back", ["at once", "later"])
async def test_a_letter_in_a_failed_wake_does_not_hurry_the_next(
    life, ruby, comes, back
):
    creature, gate = await life.creature("helper", "Mine"), _Gate()
    start = life.clock.now()
    if comes == "as the turn opens":
        ruby.session.creature.agent.plugins.register(gate)
        ruby.wake_now()
        await gate.reached.wait()
    else:
        await _hang(life, ruby)
        await wait_until(lambda: life.minds.held)
    letters.deliver(life.engine, creature, "Ruby", "once more")
    await wait_until(lambda: ruby.gem.state.news_handed)
    life.minds.fails = 1 if back == "at once" else 100
    gate.open.set()
    if life.minds.hold:
        life.minds.release()
    await life.pass_time(4 * 60)
    assert [wake["outcome"] for wake in life.wakes(start)] == ["failed"]

    life.minds.fails = 0
    await life.pass_time(60)
    assert [wake["outcome"] for wake in life.wakes(start)] == ["failed", "done"]
    # With the model back at once, the letter had a turn of its own that read it.
    was_read = (comes, back) == ("while it thinks", "at once")
    assert ('Mine writes to you > "once more"' in life.minds.read[-1]) != was_read
    handed = sum(text.count("[direct from Mine") for text in life.minds.read)
    assert handed == 1, "it was handed over once"


async def test_joined_with_a_session_of_the_user_it_stays_itself(life, ruby):
    creature = await life.creature("helper", "Mine")
    own = ruby.session.creature
    await life.engine.connect(creature, own, channel="talk")
    await life.settled()
    assert creature.graph_id == own.graph_id == ruby.session.id
    path = life.engine._session_stores[own.graph_id].kept_path
    assert ruby.gem.state.session_path == path
    assert path not in [row["path"] for row in live_sessions().rows()]
    assert creature.agent.plugins.is_enabled(
        "permgate"
    ), "the user's is asked as before"
    assert await _own(ruby) == []
    start = life.clock.now()
    ruby.wake_now()
    await life.settled()
    assert life.wakes(start)[0]["outcome"] == "done"
    assert ruby.session.creature is own

    # After a restart it is still that creature, and the other one is back too.
    await life.end()
    await life.begin()
    await life.settled()
    assert life.ruby.session.creature.creature_id == own.creature_id
    assert len(life.members(life.ruby.session.id)) == 2

    # Without the Gem it is a session of the user like any other.
    life.ruby.wake_now()
    await life.settled()
    left = life.ruby.session.creature.agent
    assert HEAD in left.get_system_prompt()
    await life.host.remove("ruby")
    # A creature of the user from now on, which knows nothing of the book about them.
    assert left.notes_elsewhere == {}
    assert HEAD not in left.get_system_prompt()
    assert path in [row["path"] for row in live_sessions().rows()]
    assert len(life.engine.list_creatures()) == 2


async def test_a_fork_of_its_session_and_of_its_work_is_the_users(life, ruby):
    life.minds.gem = [call("kt_start", task="sum up", title="Sum"), "Started."]
    ruby.wake_now()
    await life.settled()
    assert len(await _own(ruby)) == 2
    for session_id in await _own(ruby):
        store = life.engine._session_stores[session_id]
        fork = store.fork(str(life.folder / f"{session_id}.kohakutr"), at_event_id=1)
        try:
            assert started_by(fork) == {}
            assert mark_live(life.engine, "fork", fork) is not None
        finally:
            fork.close(update_status=False)


async def test_a_part_that_splits_off_is_still_its_own(life, ruby):
    life.minds.gem = [call("kt_start", task="sum up", title="Sum"), "Started."]
    ruby.wake_now()
    await life.settled()
    (work,) = set(await _own(ruby)) - {ruby.session.id}
    (worker,) = life.members(work)
    parts = []
    for creature in (worker, ruby.session.creature):
        part = await life.engine.add_creature(
            str(life.folder / "helper"), graph=creature.graph_id
        )
        await life.engine.connect(creature, part, channel="talk")
        await life.engine.disconnect(creature, part, channel="talk")
        assert part.graph_id != creature.graph_id
        parts.append(part)
    assert len(await _own(ruby)) == 4
    asked = "[direct from me] ask first"
    turns = [asyncio.create_task(part.agent.run(asked)) for part in parts]
    await wait_until(lambda: all(question_of(part) for part in parts))
    await life.pass_time(31 * 60)
    await asyncio.wait_for(asyncio.gather(*turns), 30)

    # Without the Gem, what lived with it is the user's.
    home = life.engine._session_stores[ruby.session.id]
    path = home.path
    await life.host.remove("ruby")
    store = SessionStore(path)
    assert started_by(store) == {}
    store.close(update_status=False)


async def test_a_guest_alone_does_not_keep_its_session_running(life, ruby):
    home = ruby.session.id
    guest = await take_seat(life.engine, home, guest_id="guest_1", name="claude")
    ruby.wake_now()
    await life.settled()
    assert life.wakes()[-1]["outcome"] == "done"
    await life.host.remove("ruby")
    assert home not in life.engine._session_stores
    assert guest.creature_id not in life.engine._creatures


async def test_with_limits_it_starts_work_and_comes_back(life, ruby):
    def folders():
        return FolderScope([life.folder], readable=[OWN_KIND])

    life.engine.set_limits(Limits(folders))
    life.minds.gem = [call("kt_start", task="sum up", title="Sum"), "Started."]
    ruby.wake_now()
    await life.settled()
    (work,) = set(await _own(ruby)) - {ruby.session.id}
    (worker,) = life.members(work)
    assert worker.agent.limits is not None
    assert worker.agent.registry.get_tool("bash") is None
    own = ruby.session.creature.creature_id
    await life.end()
    (life.folder / "work").mkdir()
    life.reach = {
        "folder": str(life.folder / "work"),
        "protects": lambda path: "work" not in Path(path).parts,
    }
    await life.begin()
    life.engine.set_limits(Limits(folders))
    start = life.clock.now()
    life.ruby.wake_now()
    await life.settled()
    assert life.wakes(start)[-1]["outcome"] == "done"
    creature = life.ruby.session.creature
    assert creature.creature_id == own and creature.agent.limits is not None
    # Its own folder is closed to it: it works on its ideas in that of the account.
    assert str(life.folder / "work" / ".gems" / "ruby") in life.minds.read[-1]


async def test_a_wake_that_changed_something_did_not_do_nothing(life, tmp_path):
    shop = tmp_path / "shop"
    shop.mkdir()
    git = f"git -C {shop.as_posix()} -c user.name=u -c user.email=u@x"
    for command in ("init", "commit --allow-empty -m start"):
        subprocess.run([*git.split(), *command.split()], check=True)
    log = shop / ".git" / "logs" / "refs" / "heads"
    for one in log.iterdir():
        os.utime(one, (0, 0))
    config = tmp_path / "jewel" / "config.yaml"
    text = config.read_text(encoding="utf-8").replace(
        "tools:\n", "tools:\n  - {name: bash, type: builtin}\n"
    )
    config.write_text(text, encoding="utf-8")
    opal = await life.host.create({"name": "Opal", "creature": str(config.parent)})
    await life.settled()
    note, nothing = tmp_path / "note.txt", []
    for does in (
        call("bash", f"{git} log"),
        call("bash", f"{git} commit --allow-empty -m fix"),
        call("info", name="write"),
        call("write", "fixed", path=str(note)),
    ):
        life.minds.gem = [does, "The shop is well."]
        opal.wake_now()
        await life.settled()
        (wake,) = opal.folder.diary.page(1)
        assert wake["did"] == []
        nothing.append(wake["nothing"])
    assert nothing == [True, False, True, False] and note.exists()


async def test_a_deed_in_a_turn_no_user_began_has_its_cost(life, ruby):
    await life.pass_time(DAY)
    life.minds.gem = [call("kt_work", what="tidy up"), "Noted."]
    own = ruby.session.creature
    send_direct(own, "please tidy up", sender="Friend", kind="kt_send")
    await life.settled()
    await life.pass_time(60)
    (talk,) = life.talks()
    assert (talk["calls"], talk["tokens"]["in"]) == (1, 2000)


@pytest.mark.parametrize("pause", ["long", "short"])
async def test_what_it_read_at_earlier_wakes_is_not_paid_for_again(life, ruby, pause):
    await _reads(life, ruby, "I read it.")
    await life.pass_time(2 * HOUR if pause == "long" else 60)
    if pause == "short":
        await ruby.session.creature.agent.run("how are you?")
    ruby.wake_now()
    await life.settled()
    got = life.minds.given.split("I read it.")[0].split("[/read]")[-1]
    assert ("line 77 of" in got) is (pause == "short")
    assert ("search_history" in got) is (pause == "long")
    told = "only the first lines are left" in life.minds.read[-1]
    assert told is (pause == "long")
    assert "line 0 of" in got
    # Of the wakes before, why and when stay; their lists are out of date.
    told = life.minds.given.count("[Your list and what ran then are left out.]")
    assert told == (2 if pause == "long" else 0)
    assert life.minds.given.count("You wake up.") == 3
    lists = life.minds.given.count("\nYour list:\n")
    assert lists == (1 if pause == "long" else 3)


async def _reads(life, ruby, says: str) -> str:
    """Wake it to read a long file; what its model was given last."""
    page = life.folder / "page.txt"
    page.write_text("\n".join(f"line {n} of the page" for n in range(99)), "utf-8")
    life.minds.gem = [call("read", path=page.as_posix()), says]
    ruby.wake_now()
    await life.settled()
    return life.minds.given


@pytest.mark.parametrize("between", ["nothing", "a restart"])
async def test_what_was_shortened_stays_as_it_is_and_can_be_read_again(
    life, ruby, between
):
    given = []
    for number in range(3):
        if between == "a restart" and number == 2:
            await life.end()
            await life.begin()
        given.append(await _reads(life, life.ruby, f"I read it {number}."))
        await life.pass_time(2 * HOUR)
    before, after = (
        text[text.index("You wake up") :].split("I read it 0.")[0] for text in given[1:]
    )
    assert before == after and "line 77 of" not in before

    life.minds.gem = [call("search_history", query="line 77 of the page", tool="read")]
    life.ruby.wake_now()
    await life.settled()
    assert "line 78 of the page" in life.minds.read[-1]
    creature = life.ruby.session.creature
    shown = await history(life.service, life.ruby.session.id, creature.creature_id)
    assert str(shown["events"]).count("line 77 of the page") >= 3


async def test_it_is_told_what_was_written_since_it_looked(life, ruby):
    shop = life.folder / "shop"
    shop.mkdir()
    (shop / ".gitignore").write_text("*.log", "utf-8")

    def write(name: str) -> None:
        (shop / name).write_text(name, "utf-8")
        os.utime(shop / name, (life.clock.now(), life.clock.now()))

    async def wakes() -> str:
        ruby.wake_now()
        await life.settled()
        read = life.minds.read[-1]
        await life.pass_time(60)
        return read

    def session(name: str, folder: Path) -> str:
        store = SessionStore(str(life.folder / "sessions" / f"{name}.kohakutr"))
        store.init_meta(name, "agent", "", str(folder), ["helper"])
        at = datetime.fromtimestamp(life.clock.now(), timezone.utc)
        store.meta["last_active"] = at.isoformat()
        store.close(update_status=False)
        return f"{at + timedelta(hours=5, minutes=45):%Y-%m-%d %H:%M}"

    def commit(folder: Path, words: str) -> None:
        when = f"@{int(life.clock.now())} +0000"
        env = {**os.environ, "GIT_COMMITTER_DATE": when, "GIT_AUTHOR_DATE": when}
        who = ["-c", "user.name=Ann", "-c", "user.email=ann@example.com"]
        more = ["commit", "--allow-empty", "-qm", words]
        subprocess.run(["git", *who, *more], cwd=folder, env=env, check=True)
        for log in (folder / ".git" / "logs" / "refs").rglob("*"):
            os.utime(log, (life.clock.now(), life.clock.now()))

    others = [life.folder / f"site{number}" for number in range(9)]
    for folder in others:
        folder.mkdir()
        session(f"of-{folder.name}", folder)
    subprocess.run(["git", "init", "-qb", "main"], cwd=others[4], check=True)
    commit(others[4], "The first page")
    ruby.gem.settings.timezone = "Asia/Kathmandu"
    ruby.gem.looks_after = [str(shop), str(life.folder / "not there")]
    write("old.py")
    await life.pass_time(60)
    await wakes()
    # Nothing of any project: one line for all, and one call of the model.
    before = len(life.minds.read)
    quiet = await wakes()
    assert "by whoever:\n- nothing in all 10\n" in quiet
    assert len(life.minds.read) == before + 1

    for name in ("mail.py", "noise.log", "stock.py"):
        write(name)
        await life.pass_time(1)
    commit(others[4], "Say when we are open")
    commit(others[4], "Bigger pictures")
    clock = session("orders", shop)
    life.minds.fails = 1
    await wakes()
    assert life.wakes()[-1]["outcome"] == "failed"
    told = await wakes()
    assert told.index("stock.py") < told.index("mail.py")
    assert not any(name in told for name in ("noise.log", "old.py", "not there"))
    assert f'- site4 ({others[4]}): main: 2 commits, the last "Bigger pictures"' in told
    assert "- nothing in the other 8\n" in told and "site3" not in told
    # By the clock of its user, as the time of the wake itself.
    assert "orders" in told.split("something new")[1]
    assert f"{clock}: " in told.split("something new")[1]
    life.minds.gem = [call("kt_look", at="recent")]
    assert f"{clock}: " in await wakes()
    told = await wakes()
    assert "stock.py" not in told and "orders" not in told


async def test_what_kt_could_not_look_at_is_told_later(life, ruby, monkeypatch):
    shop = life.folder / "shop"
    shop.mkdir()
    ruby.gem.looks_after = [str(shop)]

    async def wakes() -> str:
        ruby.wake_now()
        await life.settled()
        read = life.minds.read[-1]
        await life.pass_time(60)
        return read

    async def breaks(*_args) -> None:
        raise OSError("the disk does not answer")

    await wakes()
    (shop / "new.py").write_text("new", "utf-8")
    os.utime(shop / "new.py", (life.clock.now(), life.clock.now()))
    for look in ("changed", "glance"):
        with monkeypatch.context() as broken:
            broken.setattr(Manage, look, breaks)
            told = await wakes()
        assert "not known" in told.lower() and "nothing in all" not in told
    assert "new.py (" in await wakes()
    assert "nothing in all 1" in await wakes()


async def test_its_notes_and_the_words_of_its_user_stay_whole(life, ruby):
    for number in range(30):
        ruby.folder.work.add(f"entry {number} " + "x" * 80, now=0, by="gem")
    long = "and then " * 60
    life.minds.gem = [
        call("kt_work"),
        call("memory", long + "the note ends", action="write", name="shop"),
        call("memory", action="read", name="shop"),
        "I read my notes.",
    ]
    ruby.wake_now()
    await life.settled()
    await life.pass_time(2 * HOUR)
    ruby.wake_now()
    await life.settled()
    earlier = life.minds.given.split("I read my notes.")[0]
    assert "entry 29" in earlier.split("[/kt_work]")[1]
    assert "the note ends" in earlier.split("[/memory]")[-1]


async def test_no_model_is_asked_for_a_summary_of_its_own_session(
    life, ruby, monkeypatch
):
    monkeypatch.setenv("KT_SESSION_SUMMARY_SOURCE", "llm")
    asked = []

    async def compose(configured, *_rest):
        asked.append(configured)
        return "", ""

    monkeypatch.setattr(writer, "compose", compose)
    monkeypatch.setattr(writer, "is_due", lambda *_: True)
    ruby.wake_now()
    await life.settled()
    store = life.engine._session_stores[ruby.session.id]
    await hook_of(store).idle()
    assert "llm" not in asked and asked
    asked.clear()
    creature = await life.creature("helper", "Mine")
    await creature.agent.run("hello")
    await hook_of(life.engine._session_stores[creature.graph_id]).idle()
    assert "llm" in asked
