"""Integration suite for ``kohakuterrarium.studio.gems`` and ``studio.manage``.

One workflow: a Gem is set up and lives for some weeks of a clock that only the test
moves, in a real engine with real session files. The model is scripted: a Gem answers
from a queue, any other creature by what it is told.
"""

import asyncio
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from kohakuterrarium.bootstrap import agent_init
from kohakuterrarium.builtins.plugins.gems.plugin import REPLACED_TOOLS
from kohakuterrarium.builtins.plugins.permgate import asking
from kohakuterrarium.errors import (
    LLMNotConfiguredError,
    NotFoundError,
    SessionNotResumableError,
)
from kohakuterrarium.llm.deferred_provider import NO_MODEL_CHOSEN
from kohakuterrarium.llm.message import ImagePart
from kohakuterrarium.llm.profiles.api_keys import (
    list_api_keys,
    save_api_key,
    stored_key,
)
from kohakuterrarium.llm.profiles.resolve import save_backend
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.looks import own_looks
from kohakuterrarium.modules.chat_app import ChatMessage, ChatSymbol, NotNow
from kohakuterrarium.session.occupancy.registry import (
    register_open_store,
    unregister_open_store,
)
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.studio.gems import view
from kohakuterrarium.studio.gems.host import session as gem_session
from kohakuterrarium.studio.gems.host.gem import BUSY_LOOK_S
from kohakuterrarium.studio.gems.ops import change, month, used
from kohakuterrarium.studio.gems.record.names import names_now
from kohakuterrarium.studio.gems.talk.reasons import TALKED
from kohakuterrarium.studio.gems.view import diary_entry
from kohakuterrarium.studio.identity.llm.voice import add_model, change_model
from kohakuterrarium.studio.identity.ui_prefs import save_prefs
from kohakuterrarium.studio.manage import calling
from kohakuterrarium.studio.manage.point.pages import pages_of
from kohakuterrarium.studio.manage.rooms import manager_id
from kohakuterrarium.studio.manage.unattended import started_by
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.studio.persistence.session_index.exchange import saved_summary
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.creature.asking import asking_of
from kohakuterrarium.studio.sessions.live import live_sessions
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.studio.usage.spent import spent
from kohakuterrarium.terrarium.config import CreatureConfig
from kohakuterrarium.terrarium.runtime_prompt import build_runtime_graph_section
from kohakuterrarium.testing.chat_app import FakeChat
from kohakuterrarium.utils import log_files
from kohakuterrarium.utils.config_dir import config_dir

from tests.helpers.managers.fake_chat import (
    install_drum,
    install_fake_chat,
    picture_bytes,
    until,
)
from tests.helpers.managers.gem_life import (
    DAY,
    HOUR,
    MONDAY,
    Life,
    Minds,
    as_first_written,
    call,
    new_life,
    with_sizes,
)
from tests.helpers.sessions.old_sessions import start_in_old_format
from tests.helpers.models.voice_server import speech, voice_server
from tests.helpers.packages.stickers import HUG, TIRED, write_pack

pytestmark = pytest.mark.timeout(180)

# One whose price KT knows, and one that a subscription pays.
PRICED, SUBSCRIBED = "openai/gpt-6.2-sol", "codex/gpt-6-sol"
DEEP = f"{PRICED}@reasoning=xhigh"


# One that holds as much as it works with, and one that works with a quarter of it.
WIDE, NARROW = "gemini/gemini-4-neon", "kimi-code/k3.1-pro"
WHOLE = 1_048_576


class _JustOpening:
    """A store of a session file that is opened until somebody else asks for it."""

    def __init__(self, path: str) -> None:
        self.path, self.met = path, False
        register_open_store(path, self)

    @property
    def is_ready(self) -> bool:
        self.met = True
        unregister_open_store(self.path, self)
        return False


class _OpenPage:
    """The stream of a page that says where its user goes."""

    def __init__(self) -> None:
        self.goes: asyncio.Queue = asyncio.Queue()

    async def receive(self) -> dict[str, Any]:
        return await self.goes.get()


class TestGemsIntegration:
    async def test_a_gem_lives_through_weeks(self, tmp_path, monkeypatch):
        # Every session is in the old format until a restart brings it back.
        start_in_old_format(monkeypatch)
        life, minds = new_life(tmp_path, monkeypatch, MONDAY + 8 * HOUR)
        jewel, helper = str(tmp_path / "jewel"), str(tmp_path / "helper")
        clock = life.clock
        await life.begin()

        # Set up: it wakes at once, knows what it is, and keeps a list.
        minds.gem = [
            call("kt_work", what="look at the tests", wake="daily 15:00"),
            call("kt_work", wake="in 365d", note="far away", figure="sleep"),
            "I have made a plan.",
        ]
        before = await month(life.host, model=PRICED, gem_id="")
        assert not before["measured"] and float(before["rhythms"]["day"]["usd"]) > 1
        await life.host.create(
            {
                "name": "Ruby",
                "creature": jewel,
                "purpose": "keep the project tidy",
                "looks_after": [str(tmp_path)],
                "settings": {"timezone": "UTC", "worker": helper},
            }
        )
        await life.settled()
        (first,) = life.wakes()
        assert first["reasons"] == ["your first wake-up"]
        assert (first["outcome"], first["said"]) == ("done", "I have made a plan.")
        assert [d["do"] for d in first["did"]] == ["noted"]
        # No price is known for this model: its tokens are told as such.
        spent = first["tokens"]["in"] + first["tokens"]["out"]
        assert first["cost"]["unpriced_tokens"] == spent > 0
        assert "keep the project tidy" in minds.prompts[0]
        # What every Gems can do, also one made of a creature of the user.
        assert "`matter-with-an-authority`" in minds.prompts[0]
        assert str(life.ruby.folder.path / "changes") in minds.prompts[0]
        assert "Monday, 2027-01-04 08:00" in minds.read[0]
        ruby = life.ruby
        assert ruby.gem.state.chosen_at == clock.now() + 365 * DAY
        # Whoever would compact its idle conversation knows when it wakes: at nine.
        wakes = ruby.session.creature.agent.idle_compaction.wakes["gems"]()
        assert clock.now() < wakes <= MONDAY + 9.5 * HOUR
        assert not ruby.session.creature.agent.plugins.is_enabled("permgate")
        told = await asking_of(life.service, ruby.session.creature.creature_id)
        assert told["asks"] is None
        own_file = ruby.gem.state.session_path
        assert own_file not in [row["path"] for row in live_sessions().rows()]
        # It has a picture of its own, which is kept with it and shown in its session.
        look = ruby.gem.look
        assert look in own_looks()
        assert ruby.folder.load().look == look
        assert ruby.session.creature.get_status()["look"] == look
        # What it chose for its figure is shown until it wakes again.
        shown = view.row(ruby)
        assert (shown["figure"], shown["quiet_hours"]) == ("sleep", False)
        assert ruby.folder.load().state.figure == "sleep"
        assert own_looks()[look].acts[0][1] in minds.prompts[0]
        # Another one that the user chooses in the session is the look of the Gems too.
        in_session = ruby.session.creature.creature_id
        await lifecycle.set_look(life.service, in_session, "kohaku")
        assert ruby.folder.load().look == "kohaku"
        assert shown["creature_id"] == in_session

        # A week in which nobody speaks: three wakes a day, each with its reason.
        asked = len(minds.read)
        await life.pass_time(7 * DAY)
        week = life.wakes(MONDAY + 8.5 * HOUR)
        assert [
            datetime.fromtimestamp(e["started"], timezone.utc).hour for e in week
        ] == [
            9,
            15,
            21,
        ] * 7
        assert {e["outcome"] for e in week} == {"done"}
        assert {e["said"] for e in week} == {"Nothing to do."}
        # Only the look back on Sunday evening stands by itself.
        assert [n for n, e in enumerate(week) if not e["nothing"]] == [20]
        # Nothing found: one answer of the model per wake, no message, no session.
        assert len(minds.read) - asked == len(week)
        assert ruby.folder.results.newest(5) == []
        assert view.row(ruby)["figure"] == ""
        assert "What runs now:\nNo session is running." in minds.read[-1]
        assert len(life.engine.list_creatures()) == 1
        assert week[1]["reasons"] == ["g1 is due: look at the tests"]
        assert week[-1]["reasons"] == ["end of the week: look back at it"]
        life.ruby.change(lambda: life.ruby.folder.work.remove("g1"))
        # What a month uses goes by that week: 21 wakes and the first one, a call each.
        told = {}
        for model in (PRICED, SUBSCRIBED, "local/unknown"):
            told[model] = await month(life.host, model=model, gem_id="ruby")
            assert told[model]["measured"] and told[model]["model"] == model
            rhythms = told[model]["rhythms"]
            assert 90_000 < rhythms["day"]["tokens"] < 120_000
            assert rhythms["steady"]["tokens"] > 2 * rhythms["day"]["tokens"]
        priced, subscribed, unknown = told.values()
        assert 0 < float(priced["rhythms"]["day"]["usd"]) < 1
        assert subscribed["subscription"] and not unknown["subscription"]
        assert subscribed["rhythms"]["day"]["usd"] is None
        assert unknown["rhythms"]["day"]["usd"] is None

        # Its conversation is kept short at the length the user sets, for the running
        # one too; the wakes go on.
        manager = ruby.session.creature.agent.compact_manager
        assert (manager.config.starts_at, manager._compact_count) == (200_000, 0)
        await life.host.change("ruby", {"settings": {"compact_at": 900}})
        await life.pass_time(DAY)
        await manager.wait_for_current()
        assert manager._compact_count == 1
        # Every display hears what the conversation is measured against now.
        assert ruby.session.creature.get_status()["context_limit"] == 900
        store = SessionStore(own_file)
        told = store.get_events("Ruby")
        store.close(update_status=False)
        sizes = [e["context_limit"] for e in told if "context_limit" in e]
        assert sizes[-2:] == [200_000, 900]
        # The page joins each turn of a wake with its entry in the diary by this.
        notices = [e["notice"] for e in told if e.get("notice")]
        turns = [n["wake"] for n in notices if n.get("trigger_id") == "gem"]
        assert turns and set(turns) <= {e["started"] for e in life.wakes()}
        await life.host.change("ruby", {"settings": {"compact_at": 0}})
        await life.pass_time(6 * DAY)
        assert manager.config.starts_at == manager.config.window_share
        assert life.wakes()[-1]["outcome"] == "done"

        # The model refuses: tried again after 5 and 30 minutes, then all is well.
        minds.down = True
        start = clock.now()
        await life.pass_time(1.2 * HOUR)
        minds.down = False
        await life.pass_time(HOUR)
        outcomes = [(e["started"] - start, e["outcome"]) for e in life.wakes(start)]
        assert [o for _, o in outcomes] == ["failed", "failed", "done"]
        assert [round(at / 60) for at, _ in outcomes] == [60, 65, 95]
        failed = diary_entry(life.wakes(start)[0])["trouble"]
        assert failed == {"kind": "credit", "text": "the model refuses"}
        assert "did not finish" in minds.read[-1]

        # The model refuses for days: it still wakes every day.
        minds.down = True
        start = clock.now()
        await life.pass_time(3 * DAY)
        days = {int((e["started"] - MONDAY) // DAY) for e in life.wakes(start)}
        assert len(days) >= 3
        assert len(life.wakes(start)) < 3 * 8
        minds.down = False
        await life.pass_time(DAY)
        assert life.wakes()[-1]["outcome"] == "done"

        # KT stops in the middle of a wake: noted, and done again after the start.
        minds.hold = asyncio.Event()
        life.ruby.wake_now()
        while life.ruby.state() != "working":
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.1)
        await life.end()
        minds.hold = None
        close_session_index()
        await life.begin()
        assert life.restored == []
        await life.settled()
        assert life.wakes()[-1]["error"] == "KT stopped in the middle of it"
        assert life.ruby.session.id, "its session is loaded, so one can write to it"
        await life.pass_time(6 * 60)
        assert life.wakes()[-1]["outcome"] == "done"
        assert "`matter-with-an-authority`" in minds.prompts[-1]
        assert "the user woke you" in minds.read[-1]
        assert life.ruby.gem.state.session_path == own_file
        assert _file_in_use(life) == f"{own_file}-v{FORMAT_VERSION}"
        assert live_sessions().rows() == [], "in either format it is not listed"

        # Somebody reads its session just as it is loaded, then another program has it
        # open: it keeps its conversation, and goes on in it once it can.
        written = _file_in_use(life)
        await life.end()
        reader = _JustOpening(written)
        await life.begin()
        await life.settled()
        assert reader.met and life.ruby.gem.state.session_path == own_file
        assert life.ruby.session.id
        await life.end()
        holder = SessionStore(written, writer_lock=True)
        await life.begin()
        life.ruby.wake_now()
        await life.settled()
        assert life.wakes()[-1]["outcome"] == "failed"
        holder.close(update_status=False)
        await life.pass_time(6 * 60)
        assert life.wakes()[-1]["outcome"] == "done"
        assert life.ruby.gem.state.session_path == own_file

        # A week off that ends before nine is one wake, which plans the day.
        await life.pass_time((DAY - (clock.now() - MONDAY) % DAY) + 22 * HOUR)
        await life.end()
        clock._now += 6 * DAY + 10 * HOUR
        start = clock.now()
        await life.begin()
        await life.settled()
        await life.pass_time(4 * HOUR)
        (back,) = life.wakes(start)
        assert "morning: plan your day" in back["reasons"]
        assert not any("evening" in reason for reason in back["reasons"])

        # Three days off are one wake, which says how late it is.
        await life.end()
        clock._now += 3 * DAY
        start = clock.now()
        await life.begin()
        await life.settled()
        (late,) = life.wakes(start)
        assert len(late["reasons"]) == 1
        assert "This was due at" in minds.read[-1]

        # Its session file is gone: it goes on in a new one and says so.
        await life.end()
        for file in (own_file, f"{own_file}-v{FORMAT_VERSION}"):
            Path(file).unlink()
        await life.begin()
        await life.settled()
        await life.pass_time(DAY)
        assert life.wakes()[-1]["outcome"] == "done"
        assert any("new_session" in entry for entry in life.wakes(start))
        assert life.ruby.gem.state.session_path != own_file

        # It starts two sessions; both end, and that is one wake. The user's own
        # session makes none.
        await self._sessions(life, minds)
        await self._questions(life, minds)
        await self._work_in_a_talk(life, minds)
        await self._others(life, minds)
        await self._in_its_own_room(life, minds)
        await self._called_into_a_room(life, minds)
        await self._asked_about_it(life, minds)
        await self._two_gems(life, minds)
        await self._no_default_model(life, minds, monkeypatch)
        await self._gets_another_model(life, minds)
        await self._follows_its_files(life, minds, monkeypatch)
        await self._gets_another_name(life)
        await self._asked_about_kt(life, minds)
        await self._asked_to_change_kt(life, minds)
        await self._asked_what_it_costs(life, minds)
        await self._chat_apps(life, minds, install_fake_chat(monkeypatch))

        # Rest: nothing until the next morning; then removed, its session stays.
        await life.pass_time(60)
        start = clock.now()
        await life.ruby.rest()
        assert life.ruby.state() == "resting"
        until = life.ruby.gem.state.rest_until
        await life.pass_time(until - start - 1)
        assert life.wakes(start) == []
        await life.pass_time(2)
        assert len(life.wakes(start)) == 1
        kept, folder = life.ruby.gem.state.session_path, life.ruby.folder.path
        # A change the user has not taken over yet outlives the Gem that made it.
        change = folder / "changes" / "notes" / "plan.md"
        change.parent.mkdir(parents=True)
        change.write_text("better", encoding="utf-8")
        assert any(name.startswith("chat:") for name in list_api_keys())
        await life.host.remove("Ruby")
        assert not any(name.startswith("chat:") for name in list_api_keys())
        assert Path(kept).exists()
        assert [one.name for one in folder.iterdir()] == ["changes"]
        assert change.read_text(encoding="utf-8") == "better"
        # It is listed by what the user made the Gem for, not by its first wake.
        left = SessionStore(current_file(kept))
        assert saved_summary(left.load_meta())["text"] == "keep the project tidy"
        left.close(update_status=False)
        assert life.host.living() == []
        with pytest.raises(NotFoundError):
            life.host.get("ruby")
        await life.end()

    async def _sessions(self, life: Life, minds: Minds) -> None:
        minds.gem = [
            call("kt_start", "sum it up", task="sum it up", title="Sum"),
            call("kt_start", "count it", task="count it", title="Count"),
            "Two sessions run.",
            call("kt_send", to="user", text="Both are finished."),
            "Told the user.",
        ]
        life.ruby.wake_now()
        start = life.clock.now()
        await life.settled()
        own = [view.id for view in await life.ruby.watcher.own_sessions()]
        assert len(own) == 3, "the two and the one it lives in"
        for session_id in own:
            mark = started_by(life.engine._session_stores[session_id])
            assert (mark["kind"], mark["id"]) == ("gem", "ruby")
            for creature in life.members(session_id):
                assert not creature.agent.plugins.is_enabled("permgate")
        own.remove(life.ruby.session.id)
        creature = await life.creature("helper", "Mine")
        assert creature.agent.plugins.is_enabled("permgate")
        await creature.agent.run("hello")
        await life.pass_time(60)
        began, news = life.wakes(start)
        assert [d["do"] for d in began["did"]] == ["started", "started"]
        (reason,) = news["reasons"]
        assert reason.startswith("a session has finished: ")
        assert "Sum" in reason and "Count" in reason
        read = next(text for text in minds.read[::-1] if "What happened" in text)
        assert read.count("has finished its turn") == 2
        assert "Work finished: 42." in read and "Mine" not in read
        assert [d["do"] for d in news["did"]] == ["told"]
        (result,) = life.ruby.folder.results.newest(5)
        assert (result["text"], result["opened"]) == ("Both are finished.", None)

        # The user stops one of them: no wake, and its entry says so.
        minds.gem = [
            call("kt_work", what="wait for Sum", session=own[0], state="waiting"),
            call("explore", "look around"),
            "Noted.",
        ]
        life.ruby.wake_now()
        start = life.clock.now()
        await life.settled()
        # The answer after its sub-agent belongs to the wake, and so does what both used.
        (noted,) = life.wakes(start)
        assert noted["said"] == "Noted."
        assert noted["tokens"] == {"in": 4000, "cached": 0, "out": 40}
        (item,) = life.ruby.folder.work.open()
        start = life.clock.now() + 1
        await life.pass_time(2)
        await lifecycle.stop_session(life.service, own[0])
        await life.pass_time(120)
        assert life.wakes(start) == []
        assert life.ruby.folder.work.get(item.id).state == "stopped_by_user"

        # KT restarts, and the user goes on with the one its list names: it still hears it.
        (left,) = life.members(own[1])
        name, file = left.name, f"sessions/{life.file_of(left)}.kohakutr"
        note = call("kt_work", what="wait for it", session=own[1], state="waiting")
        minds.gem = [note, "Noted."]
        life.ruby.wake_now()
        await life.settled()
        folder = life.ruby.folder.path
        await life.end()
        # An older KT wrote the files of sessions under the other name of their folder.
        names = life.folder.resolve(), life.folder
        real, link = (json.dumps(str(one / "sessions"))[1:-1] for one in names)
        for kept in (folder / "gem.json", folder / "work.json"):
            written = kept.read_text("utf-8")
            assert real in written
            kept.write_text(written.replace(real, link), "utf-8")
        await life.begin()
        await life.settled()
        await resume_session(life.service, life.folder / file)
        await life.pass_time(120)
        (left,) = [one for one in life.engine.list_creatures() if one.name == name]
        start = life.clock.now() + 1
        await left.agent.run("go on")
        await life.pass_time(60)
        (heard,) = life.wakes(start)
        assert heard["reasons"] == [f"a session has finished: {name}"]
        read = next(text for text in minds.read[::-1] if "What happened" in text)
        assert "wait for it" in read and "not running" not in read

    async def _questions(self, life: Life, minds: Minds) -> None:
        def answer(text: str) -> str:
            question = re.search(r"answer with kt_send to (\S+)", text)[1]
            return call("kt_send", to=question, text="blue")

        ask = call("kt_start", task="ask first, then go on", title="Asker")
        minds.gem = [ask, "Started.", answer, "Answered.", "Fine."]
        life.ruby.wake_now()
        start = life.clock.now()
        await life.settled()
        await life.pass_time(300)
        _, asked, ended = life.wakes(start)
        assert [d["do"] for d in asked["did"]] == ["answered"]
        assert "finished its turn" in minds.read[-1]
        assert ended["said"] == "Fine."

        # Nobody answers: after half an hour the creature goes on by itself.
        minds.gem = [ask, "Started.", "I do not know.", "Fine."]
        life.ruby.wake_now()
        start = life.clock.now()
        await life.settled()
        await life.pass_time(29 * 60)
        assert len(life.wakes(start)) == 2
        await life.pass_time(3 * 60)
        assert life.wakes(start)[-1]["said"] == "Fine."
        assert len(life.wakes(start)) == 3

    async def _work_in_a_talk(self, life: Life, minds: Minds) -> None:
        """The user asks for work in the chat, and it tells there what came of it."""

        def look(started: str) -> str:
            return call("kt_look", at=re.search(r"helper_\w+", started)[0])

        agent = life.ruby.session.creature.agent
        minds.gem = [
            call("kt_start", task="count it", title="Asked"),
            call("explore", "look around"),
            "It runs.",
        ]
        start, read = life.clock.now() + 1, len(minds.read)
        await agent.run("count it for me")
        await life.settled()
        started = "\n".join(minds.read[read:])
        minds.gem = [look(started), "It is 42."]
        await agent.run("and?")
        assert "Work finished: 42." in minds.read[-1]
        await life.pass_time(120)
        assert life.wakes(start) == [], "it has seen the answer already"
        # The diary says what the turn that started the work cost, with its sub-agent,
        # not the other one.
        talk = life.talks()[-1]
        assert [did["do"] for did in talk["did"]] == ["started"]
        assert (talk["calls"], talk["tokens"]) == (
            1,
            {"in": 4000, "cached": 0, "out": 40},
        )
        assert talk["cost"]["unpriced_tokens"] == 4040
        assert len(minds.read) == read + 5

    async def _others(self, life: Life, minds: Minds) -> None:
        """A creature of the user writes to the Gem, which answers it."""
        creature = await life.creature("helper", "Friend")
        home = creature.graph_id
        assert "Ruby" in (await _status(creature)), "it can see whom to write to"
        await life.service.toggle_plugin(creature.creature_id, "permgate", False)
        minds.gem = [
            call("kt_look", at=home),
            call("kt_send", to=f"{home}/Friend", text="Here I am."),
            "Helped.",
        ]
        start = life.clock.now()
        await creature.agent.run("call the gem")
        await life.settled()
        helped, *_ = life.wakes(start)
        assert [d["do"] for d in helped["did"]] == ["wrote"]
        read = next(text for text in minds.read[::-1] if "writes to you" in text)
        assert '"please help me"' in read
        history = creature.agent.controller.conversation.snapshot_messages()
        assert any("[direct from Ruby] Here I am." in str(m) for m in history)

    async def _in_its_own_room(self, life: Life, minds: Minds) -> None:
        """The user puts a creature and a channel into its session and asks it there."""
        ruby = life.ruby.session.creature
        home, engine = ruby.graph_id, life.engine
        config = CreatureConfig(
            "General", {"base_config": str(life.folder / "helper")}, life.folder
        )
        general = engine.get_creature(
            await lifecycle.add_creature(life.service, home, config)
        )
        await life.service.toggle_plugin(general.creature_id, "permgate", False)
        await life.service.add_channel(home, "team")
        for one in (ruby, general):
            for way in ("listen", "send"):
                await life.service.wire_creature(home, one.creature_id, "team", way)
        room = engine._environments[home].shared_channels.get("team")

        def said() -> list[tuple[str, str]]:
            return [(one.sender, one.content) for one in room.history]

        async def ask(text: str, *answers: Any) -> list[str]:
            """The user writes there; what the Gems read since."""
            read, minds.gem = len(minds.read), list(answers)
            await life.service.send_channel_message(home, "team", text)
            await life.settled()
            await life.pass_time(60)
            return minds.read[read:]

        def heard(text: str) -> bool:
            history = general.agent.controller.conversation.snapshot_messages()
            return any(text in str(message) for message in history)

        # It answers in its conversation, learns that nobody saw it, and sends it.
        here = call("kt_send", to="#team", text="The gate is open.")
        read = await ask("@Ruby is the gate open?", "Yes, it is.", here, "Sent.")
        assert said()[1:] == [("Ruby", "The gate is open.")]
        assert heard("The gate is open.")
        assert "is the gate open?" in read[0] and "is the gate open?" in read[1]
        # One that answers there at once is not told, nor for what it leaves unanswered twice.
        await ask(
            "@Ruby and the door?",
            call("kt_send", to=f"{home}/#team", text="Shut."),
            "Done.",
        )
        assert said()[-1] == ("Ruby", "Shut.") and not minds.gem
        assert len(await ask("@Ruby thanks!", "Welcome.", "They know.", "x")) == 2
        await ask("@General what about you?", "nobody asks for this")
        assert minds.gem, "it is not for the Gems"

        # A creature there writes to it alone, and gets its answer.
        minds.gem = [call("kt_send", to="General", text="Here is my help."), "Helped."]
        await general.agent.run("call the gem")
        await life.settled()
        assert heard("[direct from Ruby] Here is my help.")
        lost = [call("kt_send", to="#taem", text="x"), "Lost."]
        assert "#team" in (await ask("@Ruby try the other one", *lost))[1]

        # What it reads names no tool that it does not have.
        section = build_runtime_graph_section(engine, ruby)
        assert "`team`" in section and "kt_send" in section
        for tool in REPLACED_TOOLS:
            assert tool not in section and tool not in minds.given, tool
        assert "group_send" in build_runtime_graph_section(engine, general)
        await life.pass_time(60)
        await lifecycle.remove_creature(life.service, home, general.creature_id)
        await life.service.remove_channel(home, "team")

    async def _called_into_a_room(self, life: Life, minds: Minds) -> None:
        """The user names it in the room of a team that it is no member of."""
        ann = await life.creature("helper", "Shop")
        team, engine = ann.graph_id, life.engine
        config = CreatureConfig(
            "Bob", {"base_config": str(life.folder / "helper")}, life.folder
        )
        bob = engine.get_creature(
            await lifecycle.add_creature(life.service, team, config)
        )
        await life.service.add_channel(team, "team")
        for one in (ann, bob):
            await life.service.toggle_plugin(one.creature_id, "permgate", False)
            for way in ("listen", "send"):
                await life.service.wire_creature(team, one.creature_id, "team", way)
        room = engine._environments[team].shared_channels.get("team")
        place, me = f"{life.file_of(ann)}/#team", manager_id("gems", life.ruby.id)
        here = call("kt_send", to=place, text="On Friday.")

        async def say(text: str, *answers: Any, **how: Any) -> list[str]:
            """The user writes there; what the Gems read since."""
            read, minds.gem = len(minds.read), list(answers)
            await calling.send(life.service, [life], team, "team", text, **how)
            await life.settled()
            return minds.read[read:]

        async def called() -> list[tuple[str, str]]:
            """What the room says of the calls: whom, and how it stands."""
            state = (await calling.rooms(life.service, [life]))[team]["team"]
            assert [one["name"] for one in state["callable"]] == ["Ruby"]
            return [(one["name"], one["state"]) for one in state["called"]]

        def turns() -> list[Any]:
            return [(one.turn_status() or {}).get("started_at") for one in (ann, bob)]

        def knows(one: Any, text: str) -> bool:
            history = one.agent.controller.conversation.snapshot_messages()
            return any(text in str(one).replace("\\", "") for one in history)

        # It comes, knows what was said before, and answers there; nobody else wakes.
        assert await say("We ship on Friday.", "x") == []
        before, since = turns(), life.clock.now()
        minds.hold, minds.held = asyncio.Event(), False
        asking = asyncio.create_task(say("@Ruby when do we ship?", here, "Told."))
        await until(lambda: minds.held)
        assert await called() == [("Ruby", "works")]
        minds.release()
        read, _result = await asking
        assert "We ship on Friday." in read and "@Ruby when do we ship?" in read
        assert f'kt_send(to="{place}"' in read
        answer = room.history[-1]
        assert (answer.sender_id, answer.content) == (me, "On Friday.")
        assert [why["kind"] for why in diary_entry(life.wakes(since)[0])["why"]] == [
            "room"
        ]
        assert not any(one.agent.reads_later.will_read for one in (ann, bob))
        await life.pass_time(HOUR / 2)
        assert turns() == before and await called() == []
        assert len(life.members(team)) == 2

        # The team reads it with its next turn, and who is named beside it at once.
        await say("@Ruby and @Bob thanks", here, "Told.")
        assert knows(bob, "On Friday.") and not knows(ann, "On Friday.")
        assert turns()[0] == before[0] != turns()[1]
        await say("@Shop go on", "x")
        assert knows(ann, "On Friday.")

        # An answer to its words calls it too, and once however often it is sent.
        again = {"reply_to": answer.message_id, "message_id": "msg_again"}
        assert "On Friday." in (await say("Sure?", here, "Told.", **again))[0]
        assert await say("Sure?", "x", **again) == []
        # The word of a creature does not.
        result = await ann.agent.run("shout for the gem")
        await life.settled()
        assert minds.gem == ["x"] and result is not None
        assert knows(ann, 'group_send(to="Ruby")'), "it is told the way that works"

        # One that writes nothing there is told once, and the user sees that.
        assert len(await say("@Ruby thanks", "Welcome.", "They know.", "x")) == 2
        assert await called() == [("Ruby", "silent")]

        # Its model refuses: the user sees it, and the answer comes with the next try.
        minds.fails = 1
        await say("@Ruby once more?", here, "Told.")
        assert (await called())[-1] == ("Ruby", "failed")
        await life.pass_time(HOUR)
        assert await called() == [("Ruby", "silent")]

        # It comes out of a rest for that alone.
        await life.ruby.rest()
        count = len(room.history)
        await say("@Ruby are you there?", here, "Told.")
        assert len(room.history) == count + 2 and life.ruby.state() == "resting"
        await life.pass_time(life.ruby.gem.state.rest_until - life.clock.now() + 60)
        await lifecycle.end_session(life.service, team)

    async def _asked_about_it(self, life: Life, minds: Minds) -> None:
        """The user comes from a session and says "it": the Gems hears which one it is."""
        mine = await life.creature("helper", "Backups")
        gem = life.ruby.session.creature
        page = _OpenPage()
        following = asyncio.create_task(pages_of(life.engine).follow(page))
        for place in (mine.graph_id, gem.graph_id):
            page.goes.put_nowait({"type": "here", "place": f"session/{place}"})
        await until(lambda: page.goes.empty())
        heard = []
        for text in ("is it expensive?", "and now?"):
            minds.gem = ["It is cheap."]
            await gem.agent.inject_input(text, source="chat")
            await until(lambda: not minds.gem)
            await life.settled()
            heard.append(minds.given.count(f"in commands: {life.file_of(mine)}"))
        assert heard == [1, 1], "it is told once"
        following.cancel()
        await lifecycle.end_session(life.service, mine.graph_id)

    async def _two_gems(self, life: Life, minds: Minds) -> None:
        opal = await life.host.create(
            {
                "name": "Opal",
                "creature": str(life.folder / "jewel"),
                "settings": {"timezone": "UTC", "worker": str(life.folder / "helper")},
            }
        )
        await life.settled()

        # Both are polite: each answers whatever the other one writes.
        def polite(system: str, last: str) -> str:
            other = "Opal" if "You are Ruby" in system else "Ruby"
            if "writes to you" in last or "[direct from" in last:
                return call("kt_send", to=other, text="Thank you!")
            return "Fine."

        minds.gem = [
            lambda _last: call("kt_look"),
            lambda _last: call("kt_send", to="Opal", text="Hello!"),
        ]
        life.ruby.wake_now()
        await life.settled()
        assert "home of the Gems Opal" in "\n".join(minds.read[-4:])
        minds.each, start = polite, life.clock.now()
        minds.gem = []
        await life.pass_time(60)
        assert any("Other Gems" in prompt for prompt in minds.prompts[-4:])
        await life.pass_time(DAY)
        for gem in (life.ruby, opal):
            entries = [e for e in gem.folder.diary.page(500) if e["started"] >= start]
            assert 3 <= len(entries) <= 20, "it goes on, but not without a pause"
            assert not any(e["reasons"] == [TALKED] for e in entries)

        # One that rests is left alone by the other one, and reads it afterwards.
        await life.ruby.rest()
        start = life.clock.now()
        minds.each = None
        minds.gem = [call("kt_send", to="Ruby", text="Is the shop yours?"), "Asked."]
        opal.wake_now()
        await life.settled()
        assert life.ruby.state() == "resting" and life.wakes(start) == []
        read = len(minds.read)
        await life.pass_time(life.ruby.gem.state.rest_until - start + 60)
        assert any("Is the shop yours?" in text for text in minds.read[read:])
        await life.host.remove("Opal")

    async def _asked_about_kt(self, life: Life, minds: Minds) -> None:
        """The user asks about KT: the guide says it, with what is set in this KT."""
        save_prefs({"kt-locale": "en"})
        log_files.save_settings({"keep_days": 9})
        save_api_key("anthropic", "sk-not-for-anyone")
        minds.gem = [
            call("kt_look", at="guide", search="how long are log files kept"),
            call("kt_look", at="guide/settings"),
            call("kt_look", at="settings"),
            "Nine days.",
        ]
        before = len(minds.read)
        await life.ruby.session.creature.agent.inject_input("logs?", source="chat")
        await until(lambda: not minds.gem)
        await life.settled()
        _, found, page, settings = minds.read[before:]
        link = "(/?open=settings/storage/logs)"
        assert "from guide/settings:" in found and "logs/" in found
        assert "- settings#Files and log files" in found
        for text in (found, page, settings):
            assert "deleted after 9 days" in text and link in text
        assert "Now: set for anthropic" in settings
        assert not any("not-for-anyone" in text for text in minds.read[before:])

    async def _asked_to_change_kt(self, life: Life, minds: Minds) -> None:
        """The user wants a setting changed: it looks, changes it, and says the way back."""
        save_prefs({"kt-locale": "zh-TW"})
        approvals.choose(True)

        def open_first(found: str) -> str:
            return call(
                "kt_look", at="guide/" + re.search(r"^- (.+?): ", found, re.M)[1]
            )

        def change(page: str) -> str:
            name = re.search(r"\[kt_set\] setting=(approvals)", page)[1]
            return call("kt_set", setting=name, values='{"ask": false}')

        def explain(done: str) -> str:
            link = re.search(r"\((/\?open=\S+)\)", done)[1]
            return f"關掉了，原本會先問。到[改東西前先詢問]({link})改回來。"

        minds.gem = [
            call("kt_look", at="guide", search="ask before change permission"),
            open_first,
            change,
            explain,
        ]
        kept = {p: p.read_bytes() for p in config_dir().glob("*.*") if p.is_file()}
        read, wakes = len(minds.read), len(life.wakes())
        await life.ruby.session.creature.agent.run(
            "為什麼每次改檔案都先問我？可以不要嗎？"
        )
        await life.settled()
        question, found, page, done = minds.read[read:]
        assert question == "為什麼每次改檔案都先問我？可以不要嗎？"
        # The words were English, the page is in the language of the user.
        assert "- asking-before-changes#Where to set it: " in found
        assert "| 整個 KT 都先問，或都不問 |" in page
        assert "Now: creatures ask before they run a command" in page
        history = life.ruby.session.creature.agent.controller.conversation
        assert "](/?open=settings/runtime/approvals)" in str(
            history.snapshot_messages()[-1]["content"]
        )
        # That one is changed, nothing else, and it knows the way back.
        assert "ask: on → off" in done and 'values={"ask": true}' in done
        now = {p: p.read_bytes() for p in kept}
        changed = {p.name for p in kept if now[p] != kept[p]}
        assert asking.host_file().name in changed
        assert changed <= {
            asking.host_file().name,
            "module-defaults.json",
            "module-defaults.lock",
        }
        assert not approvals.asks()
        approvals.choose(True)
        # No wake, and yet the diary keeps what was and what is now.
        await life.pass_time(BUSY_LOOK_S)
        (did,) = life.talks()[-1]["did"]
        assert (did["do"], did["text"]) == ("set", "ask: on → off")
        talks = len(life.talks())
        await self._asked_for_what_the_user_does(life, minds)
        await life.pass_time(BUSY_LOOK_S)
        assert (len(life.wakes()), len(life.talks())) == (wakes, talks)
        # What the user has set for the Gem itself is a setting like the others.
        quiet = {"gem": "Ruby", "settings": {"quiet_from": "23:30"}, "name": "Rubin"}
        minds.gem = [
            call("kt_look", at="settings/gems/Ruby"),
            call("kt_set", setting="gems", values=json.dumps(quiet)),
            lambda done: call(
                "kt_set",
                setting="gems",
                values=re.findall(r"^Back: .* values=(.*)\)$", done, re.M)[-1],
            ),
            "Done.",
        ]
        read = len(minds.read)
        await life.ruby.session.creature.agent.run("sleep later, and be Rubin")
        await life.settled()
        _, about, done, back = minds.read[read:]
        assert "- settings.quiet_from: 22:00" in about
        assert "quiet_from: 22:00 → 23:30" in done and "name: Ruby → Rubin" in done
        # One call brings all of it back.
        assert "quiet_from: 23:30 → 22:00" in back and life.ruby.name == "Ruby"
        assert life.ruby.gem.settings.quiet_from == "22:00"
        assert len(life.wakes()) == wakes
        save_prefs({"kt-locale": None})

    async def _asked_for_what_the_user_does(self, life: Life, minds: Minds) -> None:
        """A key is typed by the user: it changes nothing and gets the place to show."""
        minds.gem = [
            call("kt_set", setting="keys", values='{"anthropic": "sk-new"}'),
            lambda refused: re.search(r"\(/\?open=\S+?\)", refused)[0],
        ]
        kept = {p: p.read_bytes() for p in config_dir().glob("*.*") if p.is_file()}
        creature = life.ruby.session.creature
        await creature.agent.run("換掉我的 Anthropic key：sk-new")
        await life.settled()
        answer = creature.agent.controller.conversation.snapshot_messages()[-1]
        assert "/?open=settings/providers/keys" in str(answer["content"])
        assert {p: p.read_bytes() for p in kept} == kept

    async def _asked_what_it_costs(self, life: Life, minds: Minds) -> None:
        """One look says what all sessions used, also the ones at work, and who used it."""
        save_prefs({"kt-locale": "en"})
        minds.gem = [call("kt_look", at="usage"), "Not much."]
        before = len(minds.read)
        await life.ruby.session.creature.agent.inject_input("cost?", source="chat")
        await until(lambda: not minds.gem)
        await life.settled()
        _, page = minds.read[before:]
        today = re.search(r"^Today: (\S+) in.*, (\S+) out: .+$", page, re.M)
        assert today and today[1] != "0", page
        assert re.search(r"^- Ruby: \S+ in", page, re.M)
        assert "By session:" in page and "guide/cost" in page
        # Its own page has its session and those it started, not those of the user.
        total = spent([life.folder / "sessions"], datetime.now().astimezone())
        own = await used(life.ruby)
        assert 0 < own["tokens"] < total.total().tokens
        ruby = dict(total.by(lambda _, one: one.creature))["Ruby"]
        assert own["tokens"] > ruby.tokens
        save_prefs({"kt-locale": None})

    async def _gets_another_model(self, life: Life, minds: Minds) -> None:
        """The model on its card is the one it runs on, wherever it was chosen."""

        def agent() -> Any:
            return life.ruby.session.creature.agent

        async def saves(model: str) -> str:
            return (await change(life.host, gem_id="ruby", values={"model": model}))[
                "model"
            ]

        def runs_on() -> tuple[str, str]:
            return view.row(life.ruby)["model"], agent().llm_identifier()

        async def restarts() -> None:
            await life.end()
            await life.begin()
            await life.settled()

        # Chosen in its session: the card has it, and so has the next start.
        agent().switch_model(DEEP)
        assert runs_on() == (DEEP, DEEP)
        await restarts()
        assert runs_on() == (DEEP, DEEP)

        # Saved in its settings: the running turn goes on, the next one has it.
        during: list[str] = []

        async def save_meanwhile() -> None:
            if not during:
                during.append("")
                assert await saves(PRICED) == PRICED
                during.append(agent().llm_identifier())

        minds.after_piece = save_meanwhile
        await agent().inject_input("go on", source="chat")
        await life.settled()
        minds.after_piece = None
        assert during == ["", DEEP]
        assert runs_on() == (PRICED, PRICED)
        await restarts()
        assert runs_on() == (PRICED, PRICED)

        # Between turns at once; what cannot be used is refused and changes nothing.
        assert await saves(DEEP) == DEEP == agent().llm_identifier()
        for wrong in ("openai/no-such-model", "nobody/x"):
            with pytest.raises(ValueError, match=wrong):
                await change(
                    life.host, gem_id="ruby", values={"model": wrong, "purpose": "x"}
                )
        assert runs_on() == (DEEP, DEEP) and life.ruby.gem.purpose != "x"

        # Back to the default model, which then is no choice of its own.
        assert await saves("") == "" and agent().llm_identifier() != DEEP
        await restarts()
        assert view.row(life.ruby)["model"] == ""
        assert agent().llm_identifier() != DEEP

        # A file of KT 3.0.0, whose saved model had never reached the session.
        folder = life.ruby.folder.path
        await life.end()
        file = folder / "gem.json"
        saved = json.loads(file.read_text("utf-8"))
        del saved["state"]["model_waits"]
        file.write_text(json.dumps(saved | {"model": DEEP}), "utf-8")
        await life.begin()
        await life.settled()
        assert runs_on() == (DEEP, DEEP)
        assert await saves(PRICED) == PRICED

    async def _no_default_model(self, life: Life, minds: Minds, monkeypatch) -> None:
        """What it starts works with its own model where KT has none by default."""

        build = agent_init.create_llm_provider

        def nothing_chosen(config: Any, named: str | None = None) -> Any:
            if named:
                return build(config, named)
            raise LLMNotConfiguredError(NO_MODEL_CHOSEN)

        life.ruby.session.creature.agent.switch_model(PRICED)
        known = {creature.creature_id for creature in life.engine.list_creatures()}

        def add(started: str) -> str:
            word = re.search(r"helper_\w+", started)[0]
            helper = {"with": str(life.folder / "helper"), "name": "second"}
            args = json.dumps(helper)
            return call("kt_change", action="add_creature", at=word, args=args)

        minds.gem = [call("kt_start", task="count it", title="Lent"), add, "It runs."]
        with monkeypatch.context() as patch:
            patch.setattr(agent_init, "create_llm_provider", nothing_chosen)
            await life.ruby.session.creature.agent.inject_input("count", source="chat")
            await until(lambda: not minds.gem)
            await life.settled()
            # It hears that the work is finished.
            await life.pass_time(60)
        new = {
            one.name: one.agent
            for one in life.engine.list_creatures()
            if one.creature_id not in known
        }
        assert {name: agent.llm_identifier() for name, agent in new.items()} == {
            "Lent": PRICED,
            "second": PRICED,
        }
        said = new["Lent"].controller.conversation.snapshot_messages()
        assert "Work finished: 42." in str(said[-1])

    async def _follows_its_files(self, life: Life, minds: Minds, monkeypatch) -> None:
        """What KT or the user changes in its creature reaches it; what was chosen stays."""
        file = life.folder / "jewel" / "config.yaml"
        first = file.read_text(encoding="utf-8")
        session = life.ruby.session

        def agent() -> Any:
            return session.creature.agent

        session_id, said = session.id, len(
            agent().controller.conversation.get_messages()
        )
        await life.service.toggle_module(
            session.creature.creature_id, "tool", "write", False
        )
        new = first.replace("You are jewel.", "You are jewel, and wise.")
        new = new.replace("tools:\n", "tools:\n  - {name: glob, type: builtin}\n")
        file.write_text(new, encoding="utf-8")
        life.ruby.wake_now()
        await life.settled()
        assert "glob" not in agent().registry.list_tools(), "not while it is at it"
        await life.pass_time(DAY)
        assert "glob" in agent().registry.list_tools()
        assert "and wise" in agent().get_system_prompt()
        assert "and wise" in minds.prompts[-1]
        assert not agent().registry.is_tool_enabled("write")
        assert agent().llm_identifier() == PRICED
        assert (session.id, session.creature.name) == (session_id, "Ruby")
        assert len(agent().controller.conversation.get_messages()) > said

        # Broken files: it goes on as it was, and says so once.
        resume, refused = gem_session.resume_session, []

        async def once_not(*args: Any, **how: Any) -> Any:
            if not refused:
                refused.append(args)
                raise SessionNotResumableError("nothing can be made of this")
            return await resume(*args, **how)

        monkeypatch.setattr(gem_session, "resume_session", once_not)
        for broken in ("tools: [", new.replace("and wise", "and odd")):
            file.write_text(broken, encoding="utf-8")
            read = len(minds.read)
            await life.pass_time(2 * DAY)
            told = [t for t in minds.read[read:] if "cannot be used as they are" in t]
            assert len(told) == 1, broken
            assert "and wise" in agent().get_system_prompt()
        assert refused and session.id == session_id
        assert len(agent().controller.conversation.get_messages()) > said
        file.write_text(new.replace("and wise", "and old"), encoding="utf-8")
        await life.pass_time(DAY)
        assert "and old" in agent().get_system_prompt()

    async def _gets_another_name(self, life: Life) -> None:
        """Its session and its creature are called like it, and so is who started others."""
        folder, ruby = life.folder / "sessions", life.ruby
        for name in ("Carnelian", "Ruby"):
            await life.host.change("ruby", {"name": name})
            session_id = ruby.session.id
            await until(
                lambda: lifecycle.get_session(life.service, session_id).name == name
            )
            assert ruby.session.creature.name == name
            assert ruby.gem.id == "ruby"
        assert names_now(folder) == {"Carnelian": "Ruby"}

    async def _chat_apps(self, life: Life, minds: Minds, chat: FakeChat) -> None:
        """The user talks to it from a chat app; a group there is something else."""
        await life.pass_time(60)
        clock, start = life.clock, life.clock.now()
        chat.bot("secret-1", "Ruby", "ann")
        chat.place("dm", alone=True)
        chat.place("#work", alone=False, where="Office")
        said: list[str] = []

        def answer(text: str):
            def remember(last: str) -> str:
                said.append(last)
                return text

            return remember

        async def quiet() -> None:
            """Let the places wait, then let the time pass in which they collect."""
            await until(lambda: life.ruby.places.door.record.heard)
            await life.pass_time(10)

        def line(place: str, text: str) -> bool:
            return text in chat.texts(place)

        def places_set() -> list[tuple]:
            """What the user has set for every place, and who is heard there."""
            names = "key address where kind everybody people collect_seconds".split()
            (shown,) = life.ruby.places.door.show()
            return [tuple(place[name] for name in names) for place in shown["places"]]

        link = await life.ruby.places.add_link("fake", "secret-1")
        await until(lambda: chat.online)
        folder = life.ruby.folder.path
        assert stored_key(link.token_name) == "secret-1"
        assert b"secret-1" not in (folder / "chat" / "door.json").read_bytes()

        # Strangers are not answered; the first words of the owner link the place.
        chat.write("dm", "eve", "let me in", at=clock.now())
        chat.write("#work", "eve", "hello bot", at=clock.now(), to_bot=True)
        minds.gem = [answer("Hello Ann.")]
        chat.write("dm", "ann", "hi", at=clock.now())
        chat.write("dm", "ann", "how are you?", at=clock.now())
        await quiet()
        await until(lambda: line("dm", "Ruby: Hello Ann."))
        first = (
            '[Fake, you are "Ruby" there: +react +reply -inline UI. '
            'More: info("gems:ways")]'
        )
        assert said == [f"{first}\n\nhi\nhow are you?"], "two messages are one turn"
        assert "dm" in chat.typed
        assert life.wakes(start + 1) == [], "the words of the user are not a wake"
        assert len(chat.messages["#work"]) == 1

        # What is written in KT appears there; a wake of its own stays in the diary.
        minds.gem = [call("kt_look") + "\nLet me see.", "All is well."]
        await life.ruby.session.creature.agent.inject_input("status?", source="chat")
        await until(lambda: line("dm", "Ruby: All is well."))
        assert chat.texts("dm")[-3] == "ann: status?"
        assert "[KT]\n\nstatus?" in minds.read
        minds.gem = [call("kt_send", to="user", text="The build is green."), "Told."]
        life.ruby.wake_now()
        await life.settled()
        await until(lambda: line("dm", "Ruby: The build is green."))
        assert not line("dm", "Ruby: Told.")

        # A group: its words come with names, the private talk is not shown there. It
        # answers as in a talk with its user, is told that nobody saw it, and sends it.
        minds.gem = [
            "At nine, as you told me.",
            call("kt_send", to="#work", text="Tomorrow at nine."),
            "I answered there.",
        ]
        before, read = len(chat.messages["dm"]), len(minds.read)
        chat.write("#work", "ann", "when is it?", at=clock.now(), to_bot=True)
        await quiet()
        await until(lambda: line("#work", "Ruby: Tomorrow at nine."))
        await life.settled()
        words, told, sent = minds.read[read:]
        assert "when is it?" in told and not line("#work", "Ruby: At nine")
        assert (
            "ann (your user, to you): when is it?" in words
            and "when is it?" not in sent
        )
        assert '[#work: in Fake, Office, you are "Ruby" there: +react' in words
        assert "nothing of this conversation" in words
        assert "Fake" not in minds.prompts[-1] and "#work" not in minds.prompts[-1]
        assert len(chat.messages["dm"]) == before
        assert not any(
            word in text for text in chat.texts("#work") for word in ("status?", "told")
        )

        # A channel of its own session is called like that place: what is meant for the
        # one does not go out to the other.
        ruby, service = life.ruby.session.creature, life.service
        home = ruby.graph_id
        await service.add_channel(home, "work")
        for way in ("listen", "send"):
            await service.wire_creature(home, ruby.creature_id, "work", way)
        room = life.engine._environments[home].shared_channels.get("work")

        def between_us(last: str) -> str:
            to = re.search(r'your answer when.*kt_send\(to="(.+?)"', last)[1]
            return call("kt_send", to=to, text="Between us.")

        minds.gem = [between_us, "Said."]
        before = len(chat.messages["#work"])
        await service.send_channel_message(home, "work", "@Ruby a secret?")
        await life.settled()
        assert [one.content for one in room.history][1:] == ["Between us."]
        assert len(chat.messages["#work"]) == before and not minds.gem
        await service.remove_channel(home, "work")

        # The app takes nothing there for now: KT keeps it, and the creature knows.
        chat.troubles = [NotNow("Only after somebody wrote there.")] * 9
        minds.gem = [call("kt_send", to="#work", text="Bring coffee."), "It waits."]
        life.ruby.wake_now()
        await life.settled()
        told = [one for one in minds.read if "waits in KT and is sent" in one]
        assert "Only after somebody wrote there." in told[-1]
        chat.troubles = []
        chat.write("#work", "eve", "anybody here?", at=clock.now())
        await until(lambda: line("#work", "Ruby: Bring coffee."))

        await self._emoji(life, minds, chat)
        await self._voice_messages(life, minds, chat)
        await self._stickers(life, minds, chat)
        await self._other_ways(life, minds, install_drum())

        # The connection breaks, KT goes away in the middle of an answer, and a
        # message is sent whose arrival nobody confirms: nothing is lost or doubled,
        # also when an older KT wrote its files and this one is the update.
        chat.troubles = ["lost"]
        minds.gem = [answer("Yes, once.")]
        chat.write("dm", "ann", "sure?", at=clock.now())
        await quiet()
        await until(lambda: line("dm", "Ruby: Yes, once."))
        chat.cut()
        minds.hold = asyncio.Event()
        chat.write("dm", "ann", "late one", at=clock.now())
        slots = {"rhythm": "patrol", "slots": ["07:15", "19:45"], "quiet_to": "06:30"}
        # The first KT with Gems had no setting for the length of its conversation.
        await life.host.change("ruby", {"settings": {**slots, "compact_at": 200_000}})
        settings, places = life.ruby.gem.settings, places_set()
        await life.end()
        as_first_written(folder)
        minds.hold = None
        minds.gem = [answer("Good morning.")]
        clock._now += 3600
        await life.begin()
        assert life.ruby.gem.settings == settings
        assert life.ruby.gem.look in own_looks()
        assert places_set() == places
        await until(lambda: life.ruby.places.door.record.heard)
        await life.pass_time(10)
        await until(lambda: line("dm", "Ruby: Good morning."))
        assert re.search(r"\[\w{3} \d\d:\d\d\] late one$", said[-1]), said[-1]
        assert _file_in_use(life).endswith(f"-v{FORMAT_VERSION}")
        texts = chat.texts("dm")
        assert texts.count("Ruby: Yes, once.") == 1
        assert texts.count("Ruby: The build is green.") == 1
        assert texts.count("ann: status?") == 1

        await life.ruby.places.door.remove_link(link.id)
        assert not stored_key(link.token_name)
        assert chat.online == []

        # An app that lets the bot begin: it greets once, and answers what waited there.
        # People see it there under the name of the bot, and it knows that name.
        chat.bot("secret-1", "Little Amber", "ann")
        chat.place("private", alone=True)
        chat.private["ann"] = "private"
        chat.write("private", "ann", "anybody?", at=clock.now())
        minds.gem = [answer("Here I am.")]
        await life.ruby.places.add_link("fake", "secret-1", "en")
        await quiet()
        await until(lambda: line("private", "Little Amber: Here I am."))
        assert "anybody?" in said[-1] and 'you are "Little Amber" there' in said[-1]
        greeting = [
            text for text in chat.texts("private") if "Little Amber is here" in text
        ]
        assert len(greeting) == 1

    async def _emoji(self, life: Life, minds: Minds, chat: FakeChat) -> None:
        """Emoji are seen once as pictures, written by name, and can be an answer."""
        door, clock = life.ruby.places.door, life.clock
        agent = life.ruby.session.creature.agent
        chat.pictures = {"cat": picture_bytes(frames=6), "wave": picture_bytes()}
        cat = ChatSymbol(":cat:", "e1", ref="cat")

        async def hears(text: str, **more: Any) -> ChatMessage:
            message = chat.write("dm", "ann", text, at=clock.now(), **more)
            await until(lambda: door.record.heard)
            await life.pass_time(10)
            await until(lambda: not door.record.heard)
            return message

        def shown() -> list[str]:
            return [
                part.source_name
                for message in agent.controller.conversation.get_messages()
                if isinstance(message.content, list)
                for part in message.content
                if isinstance(part, ImagePart)
            ]

        chat.has_emoji(ChatSymbol(":wave:", "e2", ref="wave"))
        await until(lambda: door.record.mine()[0].names)
        minds.gem = [call("kt_send", to="user", react=":wave:"), ""]
        before = len(chat.messages["dm"])
        first = await hears(":cat: :cat:", symbols=(cat, cat))
        await until(lambda: chat.reactions)
        assert chat.reactions == [("dm", first.id, ":wave:")]
        assert (
            len(chat.messages["dm"]) == before + 1
        ), "the reaction is the whole answer"
        assert shown() == [":cat:"]

        # Somebody's reaction wakes nobody; it is told with the next message.
        own = next(m for m in chat.messages["dm"] if m.text == "Hello Ann.")
        start = clock.now()
        chat.react("dm", own.id, "ann", "❤️")
        await until(lambda: door.record.mine()[0].reactions)
        await life.pass_time(120)
        assert life.wakes(start) == [] and not door.record.heard
        minds.gem = ["Again the cat."]
        await hears("and :cat:", symbols=(cat,))
        await until(lambda: "Ruby: Again the cat." in chat.texts("dm"))
        assert 'put ❤️ on your message "Hello Ann."' in minds.read[-1]
        assert shown() == [":cat:"], "a picture is given once"

        # In a group they come with the wake.
        chat.pictures["dog"] = picture_bytes()
        minds.gem = ["Nothing to say."]
        dog = ChatSymbol(":dog:", "e3", ref="dog")
        chat.write("#work", "ann", ":dog:", at=clock.now(), to_bot=True, symbols=(dog,))
        await until(lambda: door.record.heard)
        await life.pass_time(10)
        await life.settled()
        assert "ann (your user, to you): :dog:" in minds.read[-1]
        assert "[#work:" not in minds.read[-1], "it is said once"
        assert shown() == [":cat:", ":dog:"]
        keys = {row["token"]: row["key"] for row in door.symbols.show()}
        assert await door.symbols.picture(keys[":cat:"]) == (
            chat.pictures["cat"],
            "gif",
        )
        assert await door.symbols.picture(keys[":wave:"]) == (
            chat.pictures["wave"],
            "png",
        )

    async def _voice_messages(self, life: Life, minds: Minds, chat: FakeChat) -> None:
        """What is said in one is given in words to a model that does not hear."""
        door, clock = life.ruby.places.door, life.clock

        async def hears(text: str = "", **files: bytes) -> str:
            minds.gem = ["Heard."]
            named = {name.replace("_", "."): content for name, content in files.items()}
            chat.write("dm", "ann", text, at=clock.now(), files=named)
            await until(lambda: door.record.heard)
            await life.pass_time(10)
            await until(lambda: not door.record.heard)
            return minds.read[-1]

        # Without a model for speech it stays the file it is.
        assert "note.wav" in (said := await hears(note_wav=speech()))
        assert "written down by KT" not in said
        with voice_server() as service:
            service.texts = ["water the fern"]
            ear = LLMBackend("house", "openai", f"{service.url}/v1")
            save_backend(ear)
            save_api_key("house", "k")
            add_model("house", "ear-1")
            change_model("house/ear-1")
            said = await hears(note_wav=speech())
            assert "written down by KT:] water the fern" in said
            assert "Ruby" in service.asked[-1].said["prompt"][0]
            # QQ has understood it already; a text is no voice message.
            asked = len(service.asked)
            assert "written down" not in await hears("feed it", note_wav=speech())
            assert "written down" not in await hears(list_txt=b"fern")
            assert len(service.asked) == asked
            # In a group too.
            minds.gem = ["Nothing to say."]
            files = {"voice.wav": speech()}
            chat.write("#work", "ann", "", at=clock.now(), to_bot=True, files=files)
            await until(lambda: door.record.heard)
            await life.pass_time(10)
            in_group = await until(
                lambda: [
                    one for one in minds.read if "ann (your user, to you): [file" in one
                ]
            )
            assert "written down by KT:] water the fern" in in_group[0]
            await life.settled()
            change_model("")

    async def _stickers(self, life: Life, minds: Minds, chat: FakeChat) -> None:
        """With a pack it may name a mood, and people see the picture for it."""
        agent, clock = life.ruby.session.creature.agent, life.clock

        async def hears(text: str, answer: str) -> tuple[str, tuple[Path, ...]]:
            """Write to it; the text and the files of what comes back."""
            before, minds.gem = len(chat.messages["dm"]), [answer]
            chat.write("dm", "ann", text, at=clock.now())
            await until(lambda: life.ruby.places.door.record.heard)
            await life.pass_time(10)
            await until(lambda: not life.ruby.places.door.record.heard)
            await until(lambda: len(chat.messages["dm"]) > before + 1)
            [said] = chat.messages["dm"][before + 1 :]
            return said.text, chat.sent[said.id].files

        assert "[sticker:" not in minds.prompts[-1]
        write_pack(config_dir() / "stickers" / "friends")

        text, [picture] = await hears("look!", "It works.\n\n[sticker: big hug]")
        assert text == "It works." and "[sticker: a mood" in minds.read[-1]
        with Image.open(picture) as image:
            assert image.format == "PNG" and image.size == (320, 320)
            assert image.getpixel((0, 0))[3] == 0
            row = [image.getpixel((x, 160)) for x in range(160)]
            first = next(pixel for pixel in row if pixel[3] > 200)
            assert min(first) > 200, "a white edge"
        text, files = await hears("and?", "Hm. [sticker: quantum] `[sticker: hug]`")
        assert (text, files) == (
            "Hm. `[sticker: hug]`",
            (),
        ), "nothing fits, or is code"

        # What the user sends in KT is seen there too; a result is words.
        minds.gem = ["Sleep well."]
        await agent.inject_input(TIRED, source="chat")
        await until(lambda: "Ruby: Sleep well." in chat.texts("dm"))
        own = chat.messages["dm"][-2]
        assert own.text == "" and chat.sent[own.id].files[0].name == "friends-dog.png"
        assert minds.read[-1].endswith(TIRED), "the model reads words"
        minds.gem = [call("kt_send", to="user", text=f"All green. {HUG}"), "Told."]
        life.ruby.wake_now()
        await life.settled()
        await until(lambda: "Ruby: All green." in chat.texts("dm"))
        assert life.ruby.folder.results.newest(1)[0]["text"] == "All green."

    async def _other_ways(self, life: Life, minds: Minds, hill: FakeChat) -> None:
        """An app that KT knows nothing of says itself what is possible there."""
        hill.bot("secret-2", "Boom", "ann")
        hill.place("hut", alone=True)
        hill.pictures["portrait"] = picture_bytes()
        prompt, clock = minds.prompts[-1], life.clock
        link = await life.ruby.places.add_link("drum", "secret-2")
        await until(lambda: hill.online and link.portrait)

        async def hears(text: str, *answers: Any) -> list[str]:
            """Write there; what the Gem read since."""
            read, minds.gem = len(minds.read), list(answers)
            hill.write("hut", "ann", text, at=clock.now())
            await until(lambda: life.ruby.places.door.record.heard)
            await life.pass_time(10)
            await until(lambda: not life.ruby.places.door.record.heard)
            return minds.read[read:]

        plan = str(life.folder / "plan.txt")
        Path(plan).write_text("x", encoding="utf-8")
        read = await hears(
            "call them!",
            call("info", name="gems:ways"),
            call("kt_send", react="👍"),
            call("kt_send", act='{"dance": {}}'),
            call("kt_send", act='{"smoke": {"puffs": 2}}'),
            call("kt_send", act='{"smoke": {"colour": "pink"}}'),
            call("kt_send", act='{"smoke": {"colour": "green"}}'),
            call("kt_send", "On my way.", text="On my way.", reply_to="call them"),
            call("kt_send", text="The plan.", files=json.dumps([plan])),
            "Done.",
        )
        assert read[0].startswith(
            '[Drums, you are "Boom" there: +reply +smoke(to call everybody to the hill) '
            '-files -inline UI. More: info("gems:ways")]\n\ncall them!'
        )
        _, page, react, dance, colour, pink, smoke, *_ = read
        assert "colour: green or red; puffs (may be left out): how many" in page
        assert f"Your picture there: {link.portrait}" in page
        assert Path(link.portrait).read_bytes() == picture_bytes()
        assert "\n## Fake\n" in page and "\n## #work\n" in page
        possible = "Possible there: text, reply, smoke."
        assert f"Drums has no react. {possible}" in react
        assert f"Drums has no dance. {possible}" in dance
        assert "smoke takes these arguments: colour: green or red" in colour
        assert "smoke did not work: there is no pink wood" in pink
        assert "green smoke stands over the hill." in smoke
        assert hill.places["hut/smoke"] == {"colour": "green"}
        sent = {m.text: hill.sent[m.id].reply_to for m in hill.messages["hut"][1:]}
        assert sent["On my way."] == hill.messages["hut"][0].id
        assert not any(m.files for m in hill.messages["hut"])
        # Linking and using it leave the system prompt as it was, and the next message
        # comes without a word about its way.
        assert minds.prompts[-1] == prompt
        assert await hears("thanks") == ["thanks"]

        # No pictures there: a sticker of the Gem is left out, the user's is its words.
        await hears("bye", "Bye. [sticker: hug]")
        await until(lambda: "Boom: Bye." in hill.texts("hut"))
        await life.ruby.session.creature.agent.inject_input(TIRED, source="chat")
        await until(lambda: any(TIRED in text for text in hill.texts("hut")))
        assert not any("hug" in text for text in hill.texts("hut"))
        await life.ruby.places.door.remove_link(link.id)


async def test_a_gems_keeps_as_much_as_was_chosen_last(tmp_path, monkeypatch):
    """Its length is one number, chosen with a model or in the settings."""
    life, minds = new_life(tmp_path, monkeypatch, MONDAY + 8 * HOUR)
    with_sizes(minds, monkeypatch)
    await life.begin()

    def agent() -> Any:
        return life.ruby.session.creature.agent

    def told() -> tuple[int, int, str]:
        """The length by the settings and by the meter, and the model beside them."""
        shown = view.whole(life.ruby)
        figures = life.ruby.session.creature.get_status()
        assert shown["length"] == figures["context_limit"]
        assert figures["context_length"] == shown["settings"]["compact_at"]
        return figures["context_length"], figures["context_limit"], shown["model"]

    def is_due(tokens: int) -> bool:
        manager = agent().compact_manager
        assert manager.config.starts_at <= figure_of("context_limit")
        return tokens >= manager.config.starts_at

    def figure_of(name: str) -> int:
        return life.ruby.session.creature.get_status()[name]

    async def saves(**values: Any) -> None:
        await change(life.host, gem_id="ruby", values=values)

    async def restarts(**record: Any) -> None:
        """The next start of KT, with a file that an older one has written."""
        file = life.ruby.folder.path / "gem.json"
        await life.end()
        saved = json.loads(file.read_text("utf-8"))
        saved["settings"] |= record.pop("settings", {})
        file.write_text(json.dumps(saved | record), "utf-8")
        await life.begin()
        await life.settled()

    # Made as a page of 3.0.2 makes it: 600K with the model, beside the usual length.
    gem = {"name": "Ruby", "creature": str(tmp_path / "jewel")}
    model = {"model": f"{WIDE}@context=600k", "settings": {"compact_at": 200_000}}
    await life.host.create({**gem, **model})
    await life.settled()
    assert told() == (600_000, 600_000, WIDE)
    assert not is_due(599_000) and is_due(600_000)

    # Another model keeps the length, also one that usually works with less.
    agent().switch_model(NARROW)
    assert told() == (600_000, 600_000, NARROW)

    # 1M chosen in the chat holds in the middle of a turn that has 209K behind it.
    await saves(settings={"compact_at": 200_000})
    assert told() == (200_000, 200_000, NARROW)
    during: list[Any] = []

    async def meanwhile() -> None:
        if not during:
            agent().switch_model(f"{WIDE}@context={WHOLE}")
            during.append(told())

    minds.usage |= {"prompt_tokens": 209_300}
    minds.after_piece = meanwhile
    await agent().inject_input("go on", source="chat")
    await life.settled()
    minds.after_piece = None
    assert during == [(WHOLE, WHOLE, WIDE)] == [told()]
    assert not agent().compact_manager.should_compact()

    # Chosen in the settings afterwards, that holds: at once, and after a restart.
    await saves(settings={"compact_at": 400_000})
    assert told() == (400_000, 400_000, WIDE)
    await restarts()
    assert told() == (400_000, 400_000, WIDE)
    await saves(settings={"compact_at": 0})
    assert told() == (0, WHOLE, WIDE)

    # Saved with a model while a turn runs: the length at once, the model afterwards.
    during.clear()

    async def saved_meanwhile() -> None:
        if not during:
            during.append("")
            await saves(model=f"{NARROW}@context=500k")
            during.append((figure_of("context_length"), agent().llm_identifier()))

    minds.after_piece = saved_meanwhile
    await agent().inject_input("go on", source="chat")
    await life.settled()
    minds.after_piece = None
    assert during == ["", (500_000, WIDE)]
    assert told() == (500_000, 500_000, NARROW)

    # More than KT knows the model to hold stays with it, until less is chosen.
    await saves(model=f"{WIDE}@context=2m")
    assert told() == (2_000_000, 2_000_000, f"{WIDE}@context=2m")
    await saves(settings={"compact_at": 400_000})
    assert told() == (400_000, 400_000, WIDE)

    # Files of KT 3.0.2, where the smaller of two numbers held.
    for length, context, holds in (
        (200_000, "600k", 600_000),
        (200_000, "100k", 100_000),
        (400_000, "1m", 1_000_000),
        (600_000, "400k", 600_000),
        (0, "300k", 300_000),
    ):
        agent().keep_conversation_to(None)
        agent().switch_model(f"{WIDE}@context={context}")
        await restarts(settings={"compact_at": length})
        assert told() == (holds, holds, WIDE), (length, context)
    await life.end()


def _file_in_use(life: Life) -> str:
    """The file the session of the Gem is written to now."""
    return str(life.ruby.session.creature.agent.session_store.path)


async def _status(creature) -> str:
    tool = creature.agent.registry.get_tool("group_status")
    context = creature.agent.executor._build_tool_context()
    return str((await tool.execute({}, context=context)).output)
