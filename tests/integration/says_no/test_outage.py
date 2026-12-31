"""Integration test for a model service that does not answer for a while.

A creature with a real provider asks a stand-in service on this computer that
fails, comes back, breaks off in the middle of an answer and refuses for good.
The clock is the test's own, so the long waits take no time.
"""

import asyncio
import json
from datetime import datetime
from types import SimpleNamespace

import pytest
import yaml

from kohakuterrarium import tool as kt_tool
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.recovery.outage import GO_ON_TEXT, wait_only_if_set
from kohakuterrarium.core.termination import TerminationChecker, TerminationConfig
from kohakuterrarium.llm.keys import editing
from kohakuterrarium.llm.keys.states import forget
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.outage import save_outage
from kohakuterrarium.llm.profiles.resolve import save_backend, save_profile
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset
from kohakuterrarium.session.history.inbound import SERVICE_BACK, as_shown
from kohakuterrarium.session import run_state
from kohakuterrarium.studio import Studio
from kohakuterrarium.studio.sessions.live.restore import restore_live_sessions
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.clock import FakeClock
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.llm_seam import real_llm_providers
from kohakuterrarium.utils.timing import work_clock
from tests.helpers.models.fake_model_server import Answer, fake_model_server
from tests.helpers.sessions.log_rows import rows_of
from tests.helpers.waiting import wait_until

START = 1_700_000_000.0
DOWN = Answer(status=503, error={"message": "The service is overloaded."})

pytestmark = pytest.mark.timeout(120)


class _World:
    """One creature, its service and the clock it waits by."""

    def __init__(self, server, engine, creature):
        self.server = server
        self.engine = engine
        self.creature = creature
        self.agent = creature.agent
        self.clock = FakeClock(START)
        self.agent.outage.clock = self.clock
        self.service = LocalTerrariumService(engine)
        self.lines: list[dict] = []
        creature.on_turn = lambda one, _: self.lines.append(self.waits())

    def waits(self) -> dict | None:
        return (self.creature.turn_status() or {}).get("outage")

    def state(self) -> str:
        return self.creature.turn_status()["state"]

    def say(self, text: str) -> asyncio.Task:
        return asyncio.create_task(self.agent.run(text, raise_on_error=False))

    async def waiting(self, attempt: int = 1) -> dict:
        """The wait before the try ``attempt``, once it has begun."""
        return await wait_until(
            lambda: (told := self.waits()) and told["try"] == attempt and told,
            timeout=20,
            what=f"try {attempt}",
        )

    async def pass_time(self, seconds: float) -> None:
        def settled() -> bool:
            told = self.waits()
            if told is None:
                return self.state() != "running"
            at = datetime.fromisoformat(told["at"]).timestamp()
            return at > self.clock.now() + 0.01

        await self.clock.advance(seconds, lambda: wait_until(settled, timeout=20))

    async def press(self, stop: bool = False) -> bool:
        where = {"creature_id": self.creature.creature_id}
        return await self.service.node_call(
            "creatures.outage",
            {**where, "stop": stop},
            creature=self.creature.creature_id,
        )

    async def kinds(self) -> list[str]:
        """The type of everything in the session, in order."""
        return [row["type"] for row in await rows_of(self.agent)]

    async def rows(self, kind: str) -> list[dict]:
        events = await rows_of(self.agent)
        return [row for row in map(as_shown, events) if row["type"] == kind]


def _write_config(server, root, **controller) -> str:
    """The provider, its model and the creature that uses it."""
    save_backend(
        LLMBackend(name="relay", backend_type="openai", base_url=server.base_url)
    )
    save_api_key("relay", "any")
    # The short retries inside one request are not what is looked at here.
    for name in ("one", "two"):
        save_profile(
            LLMPreset(
                name=name,
                provider="relay",
                model=f"{name}-model",
                max_context=100_000,
                retry_policy={"max_retries": 0},
            )
        )
    config = {
        "name": "alice",
        "system_prompt": "You are alice.",
        "controller": {"llm": "relay/one", "tool_format": "native", **controller},
        "subagents": [{"name": "explore", "type": "builtin"}],
        "input": {"type": "none"},
        "output": {"type": "none"},
    }
    (root / "alice").mkdir(exist_ok=True)
    (root / "alice" / "config.yaml").write_text(yaml.safe_dump(config), "utf-8")
    return str(root / "alice")


async def test_a_creature_goes_on_after_its_service_was_away(tmp_path, monkeypatch):
    sessions = str(tmp_path / "sessions")
    runs: list[str] = []

    @kt_tool
    async def note(text: str) -> str:
        """Write a note."""
        runs.append(text)
        return f"noted {text}"

    with real_llm_providers(), fake_model_server() as server:
        async with Terrarium(session_dir=sessions) as engine:
            config = _write_config(server, tmp_path)
            creature = await engine.add_creature(config, pwd=str(tmp_path))
            world = _World(server, engine, creature)
            world.agent.add_tool(note)
            script = server.script

            # The tool has run when the service goes away: the turn stays, and asks
            # again after half a minute, then after one and two.
            script += [Answer(call=("note", {"text": "one"})), DOWN, DOWN]
            script += [Answer("The first half", cut=True), Answer(" and the rest.")]
            turn = world.say("work")
            told = await world.waiting(1)
            assert (told["service"], told["of"], told["who"]) == ("relay", 20, "")
            assert world.state() == "running"
            asked = len(server.chats)
            await world.pass_time(29)
            assert len(server.chats) == asked
            await world.pass_time(5)
            await world.waiting(2)
            assert len(server.chats) == asked + 1
            await world.pass_time(50)
            assert len(server.chats) == asked + 1
            # The half answer stays, and the creature reads that it may go on.
            await world.pass_time(20)
            await world.waiting(3)
            await world.pass_time(140)
            result = await turn
            assert result.status == "ok"
            assert result.text == "The first half and the rest."
            assert runs == ["one"]
            *_, half, event = server.chats[-1]["messages"]
            assert (half["role"], half["content"]) == ("assistant", "The first half")
            assert event["content"] == GO_ON_TEXT
            assert [r["trigger_id"] for r in await world.rows("trigger_fired")] == [
                SERVICE_BACK
            ]
            assert world.waits() is None and world.state() == "completed"
            # Every change was told: the first wait, the second, the third, the end.
            tries = [line and line["try"] for line in world.lines]
            assert [t for t in tries if t] == [1, 2, 3] and tries[-1] is None

            # A message of the user goes at once, and the tries count anew.
            script += [DOWN, DOWN, DOWN, DOWN, Answer("both"), Answer("done too")]
            turn = world.say("first thing")
            await world.waiting(1)
            await world.pass_time(34)
            await world.waiting(2)
            # Also while the creature is paused.
            creature.pause()
            await world.agent.inject_input("second thing", source="chat")
            await world.waiting(1)
            creature.resume()
            assert "second thing" in json.dumps(server.chats[-1]["messages"])
            # So does one that a program sends with ``run``, for a turn of its own.
            asked = len(server.chats)
            also = world.say("and this")
            await wait_until(lambda: len(server.chats) == asked + 1, timeout=20)
            await world.waiting(1)
            # "Try now", then the answer.
            assert await world.press()
            assert (await turn).text == "both"
            assert (await also).text == "done too"
            assert not await world.press()

            # "Stop trying" lets the turn fail with its error and offers to go on.
            script += [DOWN, Answer("finished")]
            turn = world.say("third thing")
            await world.waiting(1)
            assert await world.press(stop=True)
            assert (await turn).status == "error"
            status = world.creature.turn_status()
            assert status["state"] == "failed" and status["cut_off"]
            assert world.creature.go_on() and not world.creature.go_on()
            await wait_until(lambda: world.state() == "completed", timeout=20)
            assert "cut_off" not in world.creature.turn_status()
            assert server.chats[-1]["messages"][-1]["content"] == GO_ON_TEXT

            # A stop by the user stays a stop.
            script += [DOWN]
            turn = world.say("fourth thing")
            await world.waiting(1)
            asked = len(server.chats)
            world.agent.interrupt()
            await turn
            assert world.waits() is None and world.state() == "interrupted"
            await world.pass_time(4000)
            assert len(server.chats) == asked

            # A sub-agent waits in its own run; its task does not come back failed.
            task = {"task": "look around", "run_in_background": False}
            script += [Answer(call=("explore", task)), DOWN, Answer("found it")]
            script += [Answer("told")]
            turn = world.say("fifth thing")
            assert (await world.waiting(1))["who"] == "explore"
            await world.pass_time(40)
            assert (await turn).text == "told"
            assert "found it" in json.dumps(server.chats[-1]["messages"])

            # The time that the service names is waited for, and no other.
            busy = {"message": "Slow down.", "code": "rate_limit_exceeded"}
            later = {"retry-after": "7200"}
            script += [Answer(status=429, error=busy, headers=later), Answer("late")]
            turn = world.say("sixth thing")
            await world.waiting(1)
            asked = len(server.chats)
            await world.pass_time(7190)
            assert len(server.chats) == asked
            await world.pass_time(20)
            assert (await turn).text == "late"

            # A short time that proves wrong does not use up the tries at once.
            soon = Answer(status=503, headers={"retry-after": "1"})
            script += [soon, soon, Answer("at last")]
            turn = world.say("sixth thing again")
            await world.waiting(1)
            await world.pass_time(2)
            await world.waiting(2)
            asked = len(server.chats)
            await world.pass_time(50)
            assert len(server.chats) == asked
            await world.pass_time(20)
            assert (await turn).text == "at last"

            # What comes back only after days ends the turn, and says when.
            quota = {"message": "Weekly usage limit reached.", "code": "usage_limit"}
            days = {"retry-after": str(3 * 24 * 3600)}
            script += [Answer(status=429, error=quota, headers=days)]
            assert (await world.say("sixth thing in days")).status == "error"
            assert world.creature.turn_status()["cut_off"]
            told = (await world.rows("processing_error"))[-1]
            at = datetime.fromisoformat(told["returns_at"]).timestamp()
            assert at == pytest.approx(world.clock.now() + 3 * 24 * 3600, abs=1)
            assert "Weekly usage limit" in told["error"]

            # Another model is asked at once: by the creature, which goes on from its
            # half answer, and by a sub-agent that has the creature's model.
            script += [Answer("Half", cut=True), DOWN, Answer(" and half.")]
            turn = world.say("sixth thing with two models")
            await world.waiting(1)
            asked = len(server.chats)
            before = world.waits()
            world.agent.switch_model("relay/two")
            await wait_until(lambda: world.waits() not in (None, before), timeout=20)
            assert len(server.chats) == asked + 1
            assert await world.press()
            assert (await turn).text == "Half and half."
            assert [c["model"] for c in server.chats[-3:]] == ["one-model"] + [
                "two-model"
            ] * 2
            assert server.chats[-1]["messages"][-1]["content"] == GO_ON_TEXT
            script += [Answer(call=("explore", task)), DOWN]
            script += [Answer("seen"), Answer("told again")]
            turn = world.say("sixth thing for a sub-agent")
            assert (await world.waiting(1))["who"] == "explore"
            world.agent.switch_model("relay/one")
            assert (await turn).text == "told again"
            assert [c["model"] for c in server.chats[-3:]] == ["two-model"] + [
                "one-model"
            ] * 2

            # Waiting is no work, for the limits of the creature and for who looks at
            # it, and each further try leaves nothing in the session.
            work = SimpleNamespace(now=1000.0)
            limits = TerminationConfig(max_duration=600, idle_timeout=300)
            world.agent._termination_checker = checker = TerminationChecker(limits)
            with monkeypatch.context() as patch:
                patch.setattr(work_clock, "awake", lambda: work.now)
                checker.attach_waits(world.agent.outage.waits)
                checker.start()
                script += [DOWN, DOWN, DOWN, Answer("worked")]
                turn = world.say("sixth thing in time")
                await world.waiting(1)
                saved = await world.kinds()
                for attempt in (2, 3):
                    work.now += 3600
                    assert await world.press()
                    await world.waiting(attempt)
                assert await world.kinds() == saved
                work.now += 3600
                assert world.creature.turn_status()["waits_since"]
                assert await world.press()
                assert (await turn).text == "worked"
                assert world.agent.is_running
            world.agent._termination_checker = None

            # What waiting does not cure fails at once, and offers to go on afterwards.
            for status, code in (
                (401, "invalid_api_key"),
                (404, "model_not_found"),
                (402, "payment_required"),
                (429, "insufficient_quota"),
            ):
                script += [
                    Answer(status=status, error={"message": "No.", "code": code})
                ]
                refused = await world.say("seventh thing")
                assert refused.status == "error"
                assert world.creature.turn_status()["cut_off"], code

            # The provider's setting holds from the next fault on.
            save_outage("relay", {"tries": 1, "first_wait": 5})
            script += [DOWN, DOWN]
            turn = world.say("eighth thing")
            await world.waiting(1)
            await world.pass_time(6)
            assert (await turn).status == "error"
            save_outage("relay", False)
            script += [DOWN]
            assert (await world.say("ninth thing")).status == "error"
            assert world.creature.turn_status()["cut_off"]

            # Another model is chosen while half an answer waits: it goes on from it,
            # and who gets the answer of the creature gets both halves.
            save_outage("relay", None)
            reads = ScriptedLLM(["thank you"])
            config = AgentConfig(name="reader", system_prompt="You read.", tools=[])
            here = {"graph": creature.graph_id, "io": "headless"}
            await engine.add_creature(config, llm=reads, **here)
            await engine.wire_output(creature, "reader")
            script += [Answer("Roses are red,", cut=True), Answer(" violets blue.")]
            turn = world.say("a poem")
            await world.waiting(1)
            world.agent.switch_model("relay/one")
            assert (await turn).text == "Roses are red, violets blue."
            *_, half, event = server.chats[-1]["messages"]
            assert (half["role"], half["content"]) == ("assistant", "Roses are red,")
            assert event["content"] == GO_ON_TEXT
            await wait_until(lambda: reads.call_log, timeout=20)
            assert "Roses are red, violets blue." in json.dumps(reads.call_log[-1])

            # A tool that a broken answer had started runs on, once, and the next
            # answer reads what it gave.
            config = _write_config(server, tmp_path, tool_format="bracket")
            other = await engine.add_creature(config, pwd=str(tmp_path))
            world = _World(server, engine, other)
            world.agent.add_tool(note)
            call = "I note it. [/note]\n@@text=two\n[note/] And"
            script += [Answer(call, cut=True), Answer(" done.")]
            turn = world.say("tenth thing")
            await world.waiting(1)
            await wait_until(lambda: runs == ["one", "two"])
            assert await world.press()
            assert (await turn).text.endswith("done.")
            assert runs == ["one", "two"]
            asked = json.dumps(server.chats[-1]["messages"])
            assert asked.count("noted two") == asked.count("I note it.") == 1
            assert asked.count(json.dumps(GO_ON_TEXT)[1:-1]) == 1

            # So it does when the user stops the tries and continues later.
            call = "Once more. [/note]\n@@text=three\n[note/] And"
            script += [Answer(call, cut=True), Answer(" finished.")]
            turn = world.say("eleventh thing")
            await world.waiting(1)
            assert await world.press(stop=True)
            assert (await turn).status == "error"
            assert world.creature.go_on()
            await wait_until(lambda: world.state() == "completed", timeout=20)
            assert runs == ["one", "two", "three"]
            asked = json.dumps(server.chats[-1]["messages"])
            assert asked.count("noted three") == asked.count("Once more.") == 1


async def test_with_every_key_at_rest_it_waits_for_the_first_that_comes_back(tmp_path):
    """A spent key and two limited ones: no wait before all of them were asked, then one
    for the shortest rest."""
    keys = ("sk-spent", "sk-long", "sk-short")
    limits = {"sk-long": "2400", "sk-short": "900"}
    with real_llm_providers(), fake_model_server() as server:
        async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
            config = _write_config(server, tmp_path)
            save_api_key("relay", keys[0])
            for key in keys[1:]:
                editing.add("relay", key, key.removeprefix("sk-"))
            creature = await engine.add_creature(config, pwd=str(tmp_path))
            world = _World(server, engine, creature)
            quota = {"message": "No credit.", "code": "insufficient_quota"}
            server.refuses[keys[0]] = Answer(status=429, error=quota)
            for key, rest in limits.items():
                server.refuses[key] = Answer(status=429, headers={"Retry-After": rest})
            turn = world.say("work")
            told = await world.waiting(1)
            assert server.keys_asked == list(keys)
            rests = datetime.fromisoformat(told["at"]).timestamp() - START
            assert 890 < rests < 1000
            del server.refuses["sk-short"]
            await world.pass_time(rests + 5)
            assert (await turn).text == "ok"
            assert server.keys_asked == [*keys, "sk-short"]


async def test_an_answer_that_its_key_breaks_off_goes_on_with_the_next_key(tmp_path):
    """Of the creature and of its sub-agent: the half that came stays, nothing is waited
    for, and the next request goes with the other key."""
    quota = {"message": "No credit.", "code": "insufficient_quota"}
    with real_llm_providers(), fake_model_server() as server:
        async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
            config = _write_config(server, tmp_path)
            save_api_key("relay", "sk-one")
            second = editing.add("relay", "sk-two", "Two")
            creature = await engine.add_creature(config, pwd=str(tmp_path))
            world = _World(server, engine, creature)

            half = Answer("The first half", ends="error", error=quota)
            server.script.extend([half, Answer(" and the rest.")])
            result = await world.say("work")
            assert (result.status, result.text) == (
                "ok",
                "The first half and the rest.",
            )
            assert server.keys_asked == ["sk-one", "sk-two"]
            assert world.waits() is None

            # Now the second key, whose sub-agent's answer breaks off; the first is paid.
            forget("relay")
            editing.put_in_order("relay", [second])
            task = {"task": "Look around", "run_in_background": False}
            server.script.extend(
                [
                    Answer(call=("explore", task)),
                    half,
                    Answer(" was seen."),
                    Answer("Yes"),
                ]
            )
            before = len(server.keys_asked)
            result = await world.say("have a look")
            assert (result.status, result.text) == ("ok", "Yes")
            asked = server.keys_asked[before:]
            assert asked == ["sk-two", "sk-two", "sk-one", "sk-one"]
            [read] = [
                message["content"]
                for message in server.chats[-1]["messages"]
                if message["role"] == "tool"
            ]
            assert read.split() == "The first half was seen.".split()


@pytest.mark.parametrize(
    ("provider", "own", "waits", "setting"),
    [
        (None, None, False, "relay"),
        ({"enabled": True}, None, True, None),
        ({"tries": 3}, None, True, None),
        (False, None, False, "relay"),
        (None, True, True, None),
        # That of the provider would change nothing.
        ({"enabled": True}, False, False, ""),
    ],
)
async def test_without_a_person_it_waits_only_when_a_setting_says_so(
    tmp_path, provider, own, waits, setting
):
    async def script_runs_it(server):
        wait_only_if_set()
        async with Terrarium() as engine:
            save_outage("relay", provider)
            config = _write_config(server, tmp_path, outage=own)
            creature = await engine.add_creature(config, pwd=str(tmp_path))
            world = _World(server, engine, creature)
            server.script += [DOWN, Answer("back")]
            turn = world.say("work")
            if waits:
                await world.waiting(1)
                assert await world.press()
            result = await turn
            assert (result.status, len(server.chats)) == (
                ("ok", 2) if waits else ("error", 1)
            )
            assert result.error_details.get("waiting_off") == setting

    with real_llm_providers(), fake_model_server() as server:
        # What the run of a script sets holds for its own task alone.
        await asyncio.create_task(script_runs_it(server))


async def test_a_creature_that_waits_when_kt_ends_goes_on_with_the_next_start(
    tmp_path, monkeypatch
):
    with real_llm_providers(), fake_model_server() as server:
        async with Studio() as studio:
            # The setting of the creature goes before the one of its provider.
            save_outage("relay", False)
            config = _write_config(
                server, tmp_path, outage={"enabled": True, "tries": 0}
            )
            session = await studio.sessions.start_creature(config, pwd=str(tmp_path))
            creature = studio.engine.get_creature(session.creatures[0]["creature_id"])
            world = _World(server, studio.engine, creature)
            server.script.append(DOWN)
            turn = world.say("the long work")
            assert (await world.waiting(1))["of"] == 0
        await asyncio.gather(turn, return_exceptions=True)

        monkeypatch.setattr(run_state, "BOOT_ID", "next-boot")
        server.reply = "done after all"
        async with Studio() as studio:
            (outcome,) = await restore_live_sessions(lambda _dir: studio.service)
            assert outcome["interrupted"] == ["alice"]
            (creature,) = studio.engine.list_creatures()
            said = creature.agent.controller.conversation.to_messages
            await wait_until(lambda: "done after all" in json.dumps(said()), timeout=20)
            assert "the long work" in json.dumps(server.chats[-1]["messages"])
