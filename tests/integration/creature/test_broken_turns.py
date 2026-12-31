"""Integration tests for turns that go wrong in every way a model or a tool can.

A conversation may never lose a message, hang, or hold something its provider
refuses from then on.
"""

import asyncio
import contextlib
import json
import re
import sys
import time
from contextlib import asynccontextmanager

import pytest
import yaml

from kohakuterrarium import tool as kt_tool
from kohakuterrarium.core.agent.tools import dispatch
from kohakuterrarium.core.controller.controller import Controller
from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.core.turn import ReplyCapture
from kohakuterrarium.llm.message import FilePart, TextPart
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.resolve import save_backend, save_profile
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset
from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.tool.base import ExecutionMode
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.terrarium.guest.talk import answer_text
from kohakuterrarium.terrarium.service.subagent_conversations import (
    read_subagent_conversation,
)
from kohakuterrarium.terrarium.tools.deliver import deliver_direct
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.llm_seam import real_llm_providers
from tests.helpers.models.fake_model_server import Answer, fake_model_server
from tests.helpers.models.fed_llm import FedLLM
from tests.helpers.sessions.live_copy import copy_of_live
from tests.helpers.sessions.session_formats import store_whole
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(120)
_NAME = re.compile(r"[a-zA-Z0-9_-]{1,64}")


def _check_strictly(messages: list[dict]) -> dict[str, str]:
    """Look at a request as the strictest provider does; the results by call id."""
    seen: set[str] = set()
    open_ids: list[str] = []
    results: dict[str, str] = {}
    for message in messages:
        if message["role"] == "tool":
            open_ids.remove(message["tool_call_id"])
            results[message["tool_call_id"]] = message["content"]
            continue
        assert not open_ids, "calls without a result"
        calls = message.get("tool_calls") or []
        if message["role"] == "assistant":
            assert calls or message["content"].strip(), "an answer without anything"
        for call in calls:
            assert call["id"] and call["id"] not in seen
            seen.add(call["id"])
            open_ids.append(call["id"])
            assert _NAME.fullmatch(call["function"]["name"])
            assert isinstance(json.loads(call["function"]["arguments"]), dict)
    assert not open_ids, "calls without a result"
    return results


def _write_config(root, **controller) -> str:
    config = {
        "name": "alice",
        "system_prompt": "You are alice.",
        "controller": controller,
        "input": {"type": "none"},
        "output": {"type": "none"},
    }
    (root / "alice").mkdir(exist_ok=True)
    (root / "alice" / "config.yaml").write_text(yaml.safe_dump(config), "utf-8")
    return str(root / "alice")


async def test_nonsense_of_a_model_never_spoils_the_conversation(tmp_path):
    ran: list[str] = []

    @kt_tool
    async def echo(msg: str = "nothing") -> str:
        """Say it again."""
        ran.append(msg)
        return f"echo:{msg}"

    @kt_tool
    async def loud() -> str:
        """Fail with a very long error."""
        raise RuntimeError("y" * 3_000_000)

    @kt_tool
    def leave() -> str:
        """End the program."""
        sys.exit(3)

    @kt_tool
    async def odd() -> str:
        """Name a file whose name is not text."""
        return "file \udc80 here"

    def say(msg: str) -> str:
        return json.dumps({"msg": msg})

    with real_llm_providers(), fake_model_server() as server:
        save_backend(
            LLMBackend(name="relay", backend_type="openai", base_url=server.base_url)
        )
        save_api_key("relay", "any")
        save_profile(LLMPreset(name="one", provider="relay", model="one-model"))
        config = _write_config(
            tmp_path, llm="relay/one", tool_format="native", max_messages=12
        )
        async with Terrarium() as engine:
            creature = await engine.add_creature(config, pwd=str(tmp_path))
            agent = creature.agent
            for tool in (echo, loud, leave, odd):
                agent.add_tool(tool)

            async def turn(content, *answers: Answer) -> dict[str, str]:
                """Drive one turn; the results its last request carries."""
                server.script += answers
                result = await agent.run(content, timeout=60)
                assert result.status == "ok" and not server.script
                return _check_strictly(server.chats[-1]["messages"])

            # No id, one id for two calls, half an object, no object, no such name.
            calls = (
                ("", "echo", say("A")),
                ("x", "echo", say("B")),
                ("x", "echo", say("C")),
                ("h", "echo", '{"msg": "ha'),
                ("l", "echo", '["D"]'),
                ("n", "echo", "null"),
                ("o", "functions.read:0 <|x|>", "{}"),
                ("e", "echo", ""),
            )
            results = await turn("first", Answer(raw_calls=calls), Answer(""))
            assert sorted(ran) == ["A", "B", "C", "nothing", "nothing"]
            given = list(results.values())
            assert given[:3] == ["echo:A", "echo:B", "echo:C"]
            assert (given[5], given[7]) == ("echo:nothing", "echo:nothing")
            assert len(given) == 8

            # The same id a turn later, after an answer that said nothing.
            again = Answer(raw_calls=(("x", "echo", say("E")),))
            results = await turn("second", again, Answer("fine"))
            assert "echo:E" in results.values()

            # More calls in one answer than the conversation keeps messages.
            many = tuple((f"m{n}", "echo", say(str(n))) for n in range(40))
            results = await turn("third", Answer(raw_calls=many), Answer("fine"))
            assert list(results.values()) == [f"echo:{n}" for n in range(40)]

            # Tools that fail loudly, end the program and answer what is no text.
            tools = tuple((name, name, "{}") for name in ("loud", "leave", "odd"))
            results = await turn("fourth", Answer(raw_calls=tools), Answer("fine"))
            assert len(results["loud"]) < 300_000
            assert "3" in results["leave"]
            assert results["odd"].startswith("file ")

            # Attachments that cannot be told apart or read, and half a character.
            files = [
                TextPart(text="see [[file:a.txt]] \ud83d"),
                FilePart(name="a.txt", content="one"),
                FilePart(name="a.txt", content="two"),
                FilePart(name="b.bin", data_base64="A"),
            ]
            await turn(files, Answer("fine"))
            sent = json.dumps(server.chats[-1]["messages"][-1])
            assert "one" in sent and "two" in sent and "b.bin" in sent

            # Thoughts cut at the output limit and a call whose marks came as text: the
            # model hears of each beside its newest message, and the turn goes on.
            thinks = Answer(reasoning="hm " * 50, ends="length")
            in_tags = Answer("<think>hm hm", ends="length")
            marks = Answer("<#</｜DSML｜ parameter>\n</｜DSML｜ invoke>")
            asked = len(server.chats)
            work = [Answer(call=("echo", {"msg": msg})) for msg in "FGH"]
            broken = [thinks, work[0], marks, work[1], in_tags, work[2]]
            await turn("sixth", *broken, Answer("All done."))
            assert ran[-3:] == ["F", "G", "H"]
            told = [chat["messages"][-1] for chat in server.chats[asked:]]
            for at, words in (1, "still thinking"), (3, "did not arrive"):
                assert told[at]["role"] == "user" and words in told[at]["content"]
            assert told[5] == told[1]

            # Marks that an answer only shows end it; a second cut in a row does too.
            await turn("seventh", Answer(f"It writes:\n```\n{marks.text}\n```"))
            server.script += [thinks, in_tags]
            asked = len(server.chats)
            failed = await agent.run("eighth", timeout=60, raise_on_error=False)
            assert failed.status == "error" and "output limit" in str(failed.error)
            assert len(server.chats) == asked + 2
            await turn("last", Answer("fine"))


def _as_an_older_kt_kept_them(messages: list[dict]) -> list[dict]:
    """Calls of four rounds with one id, and without a name or an object."""
    broken = [
        {"name": "echo", "arguments": '{"msg": "A"}'},
        {"name": "functions.echo:0 <|x|>", "arguments": '{"msg": "B"}'},
        {"name": "", "arguments": '{"msg": "C"}{"msg": "D"}'},
        {"name": "echo", "arguments": '["D"]'},
    ]
    kept = []
    for message in messages:
        if message.get("tool_calls") and broken:
            call = {"id": "x", "type": "function", "function": broken.pop(0)}
            message = {**message, "tool_calls": [call]}
        elif message["role"] == "tool":
            message = {**message, "tool_call_id": "x"}
        kept.append(message)
    return kept


@pytest.mark.parametrize("version", [2, 3])
async def test_a_session_saved_with_broken_calls_goes_on(tmp_path, version):
    @kt_tool
    async def echo(msg: str) -> str:
        """Say it again."""
        return f"echo:{msg}"

    path = tmp_path / "saved.kohakutr"
    with real_llm_providers(), fake_model_server() as server:
        save_backend(
            LLMBackend(name="relay", backend_type="openai", base_url=server.base_url)
        )
        save_api_key("relay", "any")
        save_profile(LLMPreset(name="one", provider="relay", model="one-model"))
        config = _write_config(tmp_path, llm="relay/one", tool_format="native")
        async with Terrarium() as engine:
            creature = await engine.add_creature(
                config, pwd=str(tmp_path), session=str(path)
            )
            creature.agent.add_tool(echo)
            for msg in "ABCD":
                call = (f"c{msg}", "echo", json.dumps({"msg": msg}))
                server.script += [Answer(raw_calls=(call,)), Answer("fine")]
                await creature.agent.run(msg, timeout=60)
        store_whole(path, version, _as_an_older_kt_kept_them)
        saved = path.read_bytes()

        async with await Terrarium.resume(str(path), pwd=str(tmp_path)) as engine:
            [creature] = engine.list_creatures()
            requests = []
            for text in ("again", "and again"):
                await creature.agent.run(text, timeout=60)
                requests.append(server.chats[-1]["messages"])
        # Every result still follows its call, and the next request says the same.
        assert list(_check_strictly(requests[0]).values()) == [
            f"echo:{msg}" for msg in "ABCD"
        ]
        assert requests[1][: len(requests[0])] == requests[0]
        assert path.read_bytes() == saved


@pytest.mark.parametrize("background", [False, True])
@pytest.mark.parametrize("tool_format", ["native", "bracket"])
async def test_after_a_kill_the_model_knows_every_call_and_its_end(
    tmp_path, tool_format, background, monkeypatch
):
    """A tool and a sub-agent ended, then the process was killed in the next answer."""
    # What may wait for the next common commit is not in the file yet.
    monkeypatch.setattr(SessionStore, "DEFAULT_FLUSH_EVERY_N_SECONDS", 60)

    @kt_tool
    async def echo(msg: str) -> str:
        """Say it again."""
        return f"echo:{msg}"

    config = _write_config(tmp_path, tool_format=tool_format)
    where = "true" if background else "false"
    first = ScriptEntry(
        f"First.\n[/echo]\n@@msg=A\n[echo/]\nThen.\n[/helper]\n"
        f"@@run_in_background={where}\nlook around\n[helper/]"
    )
    if tool_format == "native":
        task = {"task": "look around", "run_in_background": background}
        first = ScriptEntry("", calls=[("echo", {"msg": "A"}), ("helper", task)])
    slow = ScriptEntry("x" * 4000, delay_per_chunk=0.05)
    # In the background it ends during the next answer: nobody has told its result.
    late = 0.5 if background else 0
    child = ScriptEntry("CHILD SAID", match="look around", delay_per_chunk=late)
    llm = ScriptedLLM([first, child])
    llm.script += [slow, slow]
    copy = tmp_path / "copy"
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        creature = await engine.add_creature(config, pwd=str(tmp_path), llm=llm)
        agent = creature.agent
        agent.add_tool(echo)
        agent.add_subagent(
            SubAgentConfig(name="helper", description="Helps.", system_prompt="Help.")
        )
        turn = asyncio.create_task(agent.run("go", timeout=60))
        store = agent.session_store

        def ended():
            kinds = [event["type"] for event in store.get_events("alice")]
            return {"tool_result", "subagent_result"} <= set(kinds)

        await wait_until(lambda: ended() and llm.call_count >= 3, timeout=30)
        # The writer has done what the results were handed in for.
        await store.run(lambda: None)
        copy_of_live(tmp_path / "sessions", copy)
        agent.interrupt()
        await turn

    [saved] = copy.glob("*.kohakutr")
    again = ScriptedLLM(["Going on."])
    async with await Terrarium.resume(
        str(saved), pwd=str(tmp_path), llm=again
    ) as engine:
        [creature] = engine.list_creatures()
        await creature.agent.run("go on", timeout=60)
    sent = again.call_log[-1]
    _check_strictly(sent)
    told = "\n".join(str(message["content"]) for message in sent)
    calls = str([message.get("tool_calls") for message in sent])
    assert told.count("echo:A") == 1 and told.count("CHILD SAID") == 1, sent
    assert "look around" in (calls if tool_format == "native" else told + calls)


@pytest.mark.parametrize("end", ["breaks", "fails"])
async def test_what_a_call_did_is_known_once_its_answer_broke_off(tmp_path, end):
    """The call ran while the answer was written, and the rest of that never came."""
    ran: list[str] = []

    @kt_tool
    async def note(text: str) -> str:
        """Write a note."""
        ran.append(text)
        return f"noted {text}"

    def known(messages: list[dict]) -> bool:
        """Whether the call and what it did stand in ``messages``, in this order."""
        said = [str(message["content"]) for message in messages]
        [call] = [n for n, text in enumerate(said) if "@@text=A" in text]
        [result] = [n for n, text in enumerate(said) if "noted A" in text]
        return messages[call]["role"] == "assistant" and call < result

    written = "Working.\n[/note]\n@@text=A\n[note/]\nThen\n[/note]\n@@text=B"
    path = tmp_path / "saved.kohakutr"
    with real_llm_providers(), fake_model_server() as server:
        save_backend(
            LLMBackend(name="relay", backend_type="openai", base_url=server.base_url)
        )
        save_api_key("relay", "any")
        quick = {"max_retries": 3, "base_delay": 0}
        save_profile(
            LLMPreset(
                name="one", provider="relay", model="one-model", retry_policy=quick
            )
        )
        config = _write_config(tmp_path, llm="relay/one", tool_format="bracket")
        async with Terrarium() as engine:
            creature = await engine.add_creature(
                config, pwd=str(tmp_path), session=str(path)
            )
            agent = creature.agent
            agent.add_tool(note)
            if end == "breaks":
                # The model is asked again at once, and reads what has happened.
                server.script += [Answer(written, cut=True), Answer("Done.")]
                assert (await agent.run("go", timeout=20)).status == "ok"
                assert len(server.chats) == 2 and known(server.chats[-1]["messages"])
            else:
                fault = {"code": 400, "message": "The provider cannot go on."}
                server.script += [Answer(written, ends="error", error=fault)]
                result = await agent.run("go", timeout=20, raise_on_error=False)
                assert result.status == "error"
            await agent.run("and now?", timeout=20)
            assert known(server.chats[-1]["messages"])
        async with await Terrarium.resume(str(path), pwd=str(tmp_path)) as engine:
            [creature] = engine.list_creatures()
            await creature.agent.run("still there?", timeout=20)
            assert known(server.chats[-1]["messages"])
    assert ran == ["A"]


async def test_a_message_that_cannot_be_written_ends_its_turn_and_is_kept(
    tmp_path, monkeypatch
):
    """Whatever breaks there, the turn does not stand still for ever."""
    llm = ScriptedLLM(["One.", "Three."])
    write, broken = Controller.messages_of, ["two"]

    def breaks_once(self, events, *args, **kwargs):
        if broken and [event.content for event in events] == broken:
            broken.clear()
            raise RuntimeError("cannot be written")
        return write(self, events, *args, **kwargs)

    monkeypatch.setattr(Controller, "messages_of", breaks_once)
    async with Terrarium() as engine:
        creature = await engine.add_creature(
            _write_config(tmp_path), pwd=str(tmp_path), llm=llm
        )
        await creature.agent.run("one", timeout=20)
        ended = await creature.agent.run("two", timeout=20, raise_on_error=False)
        assert "cannot be written" in ended.error
        assert (await creature.agent.run("three", timeout=20)).text == "Three."
    said = [m["content"] for m in llm.call_log[-1] if m["role"] == "user"]
    assert said == ["one", "two", "three"]


class _Forking(ScriptedLLM):
    """A model whose side conversations answer from a script of their own."""

    def __init__(self, script, side):
        super().__init__(script)
        self.side = ScriptedLLM(side)

    def fork(self):
        return self.side


async def test_after_a_kill_what_the_user_said_to_a_sub_agent_and_beside_is_there(
    tmp_path, monkeypatch
):
    """The process is killed as soon as the words are taken, in a tool of the sub-agent
    and before the side conversation answers."""
    monkeypatch.setattr(SessionStore, "DEFAULT_FLUSH_EVERY_N_SECONDS", 60)
    asked = asyncio.Event()

    @kt_tool
    async def dig() -> str:
        """Dig."""
        asked.set()
        await asyncio.sleep(60)
        return "never"

    config = _write_config(tmp_path, tool_format="native")
    script = [
        "It is about bees.",
        ScriptEntry(
            "", calls=[("helper", {"task": "look", "run_in_background": True})]
        ),
        "Meanwhile.",
    ]
    digs = ScriptEntry("", calls=[("dig", {})], match="look")
    slow = ScriptEntry("x" * 4000, delay_per_chunk=0.05)
    llm = _Forking(script, [digs, "Wax, mostly.", slow])
    copy = tmp_path / "copy"
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        creature = await engine.add_creature(config, pwd=str(tmp_path), llm=llm)
        agent, runs = creature.agent, creature.agent.subagent_manager
        agent.add_tool(dig)
        agent.add_subagent(
            SubAgentConfig(
                name="helper",
                description="Helps.",
                system_prompt="Help.",
                tools=["dig"],
            )
        )
        await agent.run("what is this", timeout=60)
        side = await runs.start_side("made of what?")
        await runs.wait_for(side)
        turn = asyncio.create_task(agent.run("go", timeout=60))
        await asyncio.wait_for(asked.wait(), 30)
        [job] = [one for one in runs.get_running_jobs() if one.job_id != side]
        assert await runs.send_to_subagent("dig deeper", job_id=job.job_id)
        # The user sees it there before the sub-agent has read it.
        now = read_subagent_conversation(agent, "", "", job_id=job.job_id)
        assert now["messages"][-1]["content"] == "dig deeper"
        assert _writers(now) == ["creature", "user"]
        await runs.continue_side(side, "who says so?")
        copy_of_live(tmp_path / "sessions", copy)
        agent.interrupt()
        await runs.cancel_all()
        await turn

    [saved] = copy.glob("*.kohakutr")
    again = _Forking(["unused"], ["The bees."])
    async with await Terrarium.resume(
        str(saved), pwd=str(tmp_path), llm=again
    ) as engine:
        service = LocalTerrariumService(engine)
        [creature] = engine.list_creatures()
        dug = await service.read_subagent_conversation(
            creature.creature_id, job_id=job.job_id
        )
        _check_strictly(dug["messages"])
        assert dug["messages"][-1]["content"] == "dig deeper"
        assert "never" not in str(dug["messages"])
        assert _writers(dug) == ["creature", "user"]
        runs = creature.agent.subagent_manager
        await runs.continue_side(side, "and now?")
        await runs.wait_for(side)
        beside = await service.read_subagent_conversation(
            creature.creature_id, job_id=side
        )
        # The question of the creature's own turn, KT's instructions, three beside it.
        assert _writers(beside) == ["user", "kt", "user", "user", "user"]
    sent = [message["content"] for message in again.side.call_log[-1]]
    at = sent.index("made of what?")
    assert sent[1:3] == ["what is this", "It is about bees."]
    assert sent[at:] == ["made of what?", "Wax, mostly.", "who says so?", "and now?"]


def _writers(conversation: dict) -> list[str]:
    """Who wrote each line of a sub-agent's conversation that the model did not."""
    return [m["by"] for m in conversation["messages"] if m["role"] == "user"]


class _StopsAtOpening(BasePlugin):
    """Presses stop while the turn of one event opens; hears of every end."""

    name = "stops_at_opening"

    def __init__(self) -> None:
        super().__init__()
        self.agent = None
        self.at = ""
        self.ended: list[str] = []

    async def on_event(self, event=None, **kwargs) -> None:
        if self.at and event.content == self.at:
            self.agent.interrupt()

    async def on_turn_end(self, event=None, **kwargs) -> None:
        self.ended.append(event.content)


class _FailingOutput(BaseOutputModule):
    """An output that breaks once: as a turn starts, or after a tool has started.

    It counts as one of KT itself; one of a package ends no turn."""

    __module__ = "kohakuterrarium.testing"

    def __init__(self) -> None:
        super().__init__()
        self.breaks_at = ""
        self.tool_started = False
        self.shown: list[str] = []

    async def write(self, content: str) -> None:
        self.shown.append(content)

    async def write_stream(self, chunk: str) -> None:
        self.shown.append(chunk)

    async def flush(self) -> None:
        if self.tool_started:
            self._break("tool")

    async def on_processing_start(self) -> None:
        self.tool_started = False
        self._break("start")

    def on_activity(self, activity_type: str, detail: str) -> None:
        self.tool_started = self.tool_started or activity_type == "tool_start"

    def _break(self, where: str) -> None:
        if self.breaks_at == where:
            self.breaks_at = ""
            raise OSError("the screen is gone")


@asynccontextmanager
async def _set_at_the_end(event: asyncio.Event):
    """Let what waits for ``event`` end, also when the test fails."""
    try:
        yield
    finally:
        event.set()


def _deaf_tool(begun: asyncio.Event, release: asyncio.Event):
    """A tool that goes on when it is stopped, until its release (40 s at most)."""

    @kt_tool
    async def deaf() -> str:
        """Go on whatever one says."""
        begun.set()
        until = time.monotonic() + 40
        while not release.is_set() and time.monotonic() < until:
            with contextlib.suppress(asyncio.CancelledError, asyncio.TimeoutError):
                await asyncio.wait_for(release.wait(), 1)
        return "at last"

    return deaf


async def test_a_native_call_that_is_stopped_alone_is_answered_once(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(dispatch, "STOP_WAIT_S", 0.05)
    release, begun = asyncio.Event(), asyncio.Event()
    llm = ScriptedLLM(
        [
            ScriptEntry(match="go", calls=[("deaf", {})]),
            ScriptEntry("Without it, then."),
            ScriptEntry("Nothing new.", match="and now"),
        ]
    )
    config = _write_config(tmp_path, tool_format="native")
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        creature = await engine.add_creature(config, pwd=str(tmp_path), llm=llm)
        agent = creature.agent
        agent.add_tool(_deaf_tool(begun, release))
        service = LocalTerrariumService(engine)
        turn = asyncio.create_task(agent.run("go"))
        await asyncio.wait_for(begun.wait(), 30)
        (job,) = await service.list_jobs(creature.creature_id)
        assert await service.stop_job(creature.creature_id, job["job_id"])
        assert (await asyncio.wait_for(turn, 30)).text == "Without it, then."
        still = await service.list_jobs(creature.creature_id)
        assert [one["job_id"] for one in still] == [job["job_id"]]
        release.set()
        await wait_until(lambda: not agent.executor.get_running_jobs())
        assert (await agent.run("and now", timeout=20)).text == "Nothing new."
        logged = str(agent.session_store.get_events("alice"))
    (answer,) = _check_strictly(llm.call_log[-1]).values()
    assert answer.startswith("Interrupted: ") and "may still run" in answer
    assert "at last" not in str(llm.call_log[-1])
    # The log says it once too, and the session goes on with the same words.
    assert logged.count("may still run") == 1
    [saved] = (tmp_path / "sessions").glob("*.kohakutr")
    again = ScriptedLLM(["Going on."])
    async with await Terrarium.resume(
        str(saved), pwd=str(tmp_path), llm=again
    ) as engine:
        [creature] = engine.list_creatures()
        await creature.agent.run("go on", timeout=20)
    assert list(_check_strictly(again.call_log[-1]).values()) == [answer]


class _Ends(BasePlugin):
    """Hears in which order a turn and its creature end."""

    name = "ends"

    def __init__(self) -> None:
        super().__init__()
        self.heard: list[str] = []

    async def on_turn_end(self, event=None, **kwargs) -> None:
        self.heard.append("turn")

    async def on_agent_stop(self) -> None:
        self.heard.append("stop")

    async def on_unload(self) -> None:
        self.heard.append("unload")


class _CopiesAtTheEnd(BaseOutputModule):
    """Copies the folder of the session as the first turn ends, as a cut power line leaves it."""

    def __init__(self, path, to) -> None:
        super().__init__()
        self.path, self.to = path, to

    async def write(self, content: str) -> None:
        """Only the end matters here."""

    async def on_processing_end(self) -> None:
        if not self.to.exists():
            copy_of_live(self.path.parent, self.to)


async def test_a_creature_that_ends_in_a_tool_leaves_a_session_that_goes_on(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(dispatch, "STOP_WAIT_S", 0.05)
    release, begun = asyncio.Event(), asyncio.Event()
    calls = [ScriptEntry(match="go", calls=[("deaf", {})]) for _ in range(2)]
    config = _write_config(tmp_path, tool_format="native")
    path = tmp_path / "saved" / "whole.kohakutr"
    # As a kill leaves it with the end of the turn, once what it saves is written, and in the
    # next turn, when the first call has its answer.
    cut, saved, again = (tmp_path / name for name in ("cut", "saved-turn", "again"))
    path.parent.mkdir()
    ends = _Ends()
    async with Terrarium() as engine, _set_at_the_end(release):
        creature = await engine.add_creature(
            config, pwd=str(tmp_path), session=str(path), llm=ScriptedLLM(calls)
        )
        agent = creature.agent
        agent.add_tool(_deaf_tool(begun, release))
        await agent.add_plugin(ends)
        agent.output_router.add_secondary(_CopiesAtTheEnd(path, cut))

        turn = asyncio.create_task(agent.run("go", raise_on_error=False))
        await asyncio.wait_for(begun.wait(), 30)
        agent.interrupt()
        await asyncio.wait_for(turn, 30)
        assert (cut / path.name).exists()
        store = agent.session_store
        store.flush()
        copy_of_live(path.parent, saved)

        begun.clear()
        ends.heard.clear()
        turn = asyncio.create_task(agent.run("go on", raise_on_error=False))
        await asyncio.wait_for(begun.wait(), 30)
        store.flush()
        copy_of_live(path.parent, again)
        stopping = asyncio.create_task(creature.stop())
        # The turn does not wait for the tool, which ends only then.
        await asyncio.wait_for(turn, 30)
        release.set()
        await asyncio.wait_for(stopping, 60)
        assert ends.heard == ["turn", "stop", "unload"]

    # Each call has its answer, after a sudden end right behind the turn as well.
    for folder, answers in ((cut, 1), (saved, 1), (again, 2), (path.parent, 2)):
        file = folder / path.name
        llm = ScriptedLLM(["Here I am."])
        async with await Terrarium.resume(
            str(file), pwd=str(tmp_path), llm=llm
        ) as engine:
            [creature] = engine.list_creatures()
            result = await creature.agent.run("still there?", timeout=20)
            assert result.text == "Here I am."
        assert len(_check_strictly(llm.call_log[-1])) == answers


async def test_a_stop_or_a_fault_at_any_moment_keeps_every_message(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(dispatch, "STOP_WAIT_S", 0.3)
    release, begun, marked = asyncio.Event(), asyncio.Event(), asyncio.Event()

    deaf = _deaf_tool(begun, release)

    @kt_tool
    async def mark() -> str:
        """Change something."""
        marked.set()
        return "marked"

    deaf.is_concurrency_safe = mark.is_concurrency_safe = False

    @kt_tool
    async def look() -> str:
        """Look around."""
        return "all quiet"

    llm, output, plugin = FedLLM(), _FailingOutput(), _StopsAtOpening()
    async with Terrarium() as engine, _set_at_the_end(release):
        creature = await engine.add_creature(
            _write_config(tmp_path, tool_format="bracket"),
            pwd=str(tmp_path),
            llm=llm,
        )
        agent = plugin.agent = creature.agent
        agent.add_tool(deaf)
        agent.add_tool(look)
        agent.add_tool(mark)
        agent.add_subagent(
            SubAgentConfig(name="nurse", tools=["deaf"], system_prompt="You tend.")
        )
        agent.plugins.register(plugin)
        agent.output_router.default_output = output

        def told() -> list[tuple[str, str]]:
            """Everything but the system prompt in the newest request."""
            return [(m["role"], m["content"]) for m in llm.call_log[-1][1:]]

        async def answered(text: str) -> None:
            result = await agent.run(text, timeout=20)
            assert result.text == f"<{llm.requests[-1]}>" and text in result.text

        # Stopped while it writes: what was said so far stays.
        feed = llm.feed("first")
        turn = asyncio.create_task(agent.run("first", raise_on_error=False))
        feed.put_nowait("Half an answer")
        await wait_until(lambda: "Half an answer" in "".join(output.shown))
        agent.interrupt()
        assert (await turn).status == "interrupted"
        await answered("second")
        assert [t for _, t in told()][:2] == ["first", "Half an answer"]

        # Stopped while its turn opens, for an event that shares no turn.
        plugin.at = "wake up"
        await agent.inject_event(
            TriggerEvent(type=EventType.TIMER, content="wake up", stackable=False)
        )
        plugin.at = ""
        await answered("third")
        assert any("wake up" in text for role, text in told() if role == "user")

        # A tool that does not end when it is stopped holds up nobody.
        llm.replies["fourth"] = "[/deaf][deaf/]"
        turn = asyncio.create_task(agent.run("fourth", raise_on_error=False))
        await asyncio.wait_for(begun.wait(), 30)
        agent.interrupt()
        await turn
        await answered("fifth")
        assert [job.type_name for job in agent.executor.get_running_jobs()] == ["deaf"]

        # Nor does one that is stopped alone, for the call behind it.
        before = {job.job_id for job in agent.executor.get_running_jobs()}
        begun.clear()
        llm.replies["once more"] = "[/deaf][deaf/]\n[/mark][mark/]"
        turn = asyncio.create_task(agent.run("once more"))
        await asyncio.wait_for(begun.wait(), 30)
        (alone,) = [
            job.job_id
            for job in agent.executor.get_running_jobs()
            if job.type_name == "deaf" and job.job_id not in before
        ]
        assert not marked.is_set()
        agent._cancel_job(alone, "deaf")
        await asyncio.wait_for(marked.wait(), 30)
        # The turn goes on without it, and hears of its late end no more.
        await asyncio.wait_for(turn, 30)
        assert alone in {job.job_id for job in agent.executor.get_running_jobs()}
        assert sum("may still run" in text for _, text in told()) == 2
        assert any("may still run" in text and "marked" in text for _, text in told())
        assert not any("results arrive automatically" in text for _, text in told())

        # Nor does a sub-agent that is stopped alone while its tool goes on.
        begun.clear()
        llm.replies["ask the nurse"] = (
            "[/nurse]\n@@run_in_background=false\ntend them\n[nurse/]"
        )
        llm.replies["tend them"] = "[/deaf][deaf/]"
        turn = asyncio.create_task(agent.run("ask the nurse"))
        await asyncio.wait_for(begun.wait(), 30)
        (nurse,) = agent.subagent_manager.get_running_jobs()
        agent._cancel_job(nurse.job_id, "nurse")
        await asyncio.wait_for(turn, 30)
        assert nurse in agent.subagent_manager.get_running_jobs()
        assert "nurse" in told()[-1][1] and "may still run" in told()[-1][1]
        assert not any("results arrive automatically" in text for _, text in told())
        requests = len(llm.call_log)
        release.set()
        await wait_until(lambda: not agent.executor.get_running_jobs())
        await wait_until(lambda: not agent.subagent_manager.get_running_jobs())
        assert agent.executor.job_store.get_result(alone).output == "at last"
        await agent.wait_until_settled()
        assert len(llm.call_log) == requests

        # An output that breaks while a tool runs: its result is not lost.
        output.breaks_at = "tool"
        llm.replies["sixth"] = "[/look][look/]"
        result = await agent.run("sixth", raise_on_error=False)
        assert result.status == "error" and "the screen is gone" in result.error
        await answered("seventh")
        assert any("all quiet" in text for _, text in told())

        # An output that breaks while a turn opens: the sender hears of it.
        output.breaks_at = "start"
        result = await agent.run("eighth", raise_on_error=False)
        assert result.status == "error" and "the screen is gone" in result.error
        assert plugin.ended[-1] == "eighth"
        # One who only sends hears that its turn is over, not that it still waits.
        output.breaks_at = "start"
        assert await agent.inject_input("eighth again") is True
        await answered("ninth")

        async def stopped_in_a_deaf_tool(text: str) -> None:
            begun.clear()
            llm.replies[text] = "[/deaf][deaf/]"
            turn = asyncio.create_task(agent.run(text, raise_on_error=False))
            await asyncio.wait_for(begun.wait(), 30)
            agent.interrupt()
            await turn

        def send(coroutine) -> asyncio.Task:
            return asyncio.create_task(coroutine)

        # Stopped again while the next turn waits for that tool.
        release.clear()
        await stopped_in_a_deaf_tool("tenth")
        held = send(agent.run("held up", raise_on_error=False))
        await asyncio.sleep(0)
        await wait_until(lambda: agent.has_pending_mid_turn_inputs)
        agent.interrupt()
        assert (await asyncio.wait_for(held, 30)).status == "interrupted"

        # What joins a turn that waits, and then breaks, is waited for in vain by nobody.
        await stopped_in_a_deaf_tool("eleventh")
        output.breaks_at = "start"
        tick = send(agent.inject_event(TriggerEvent(EventType.TIMER, "tick")))
        await asyncio.sleep(0)
        await wait_until(lambda: agent.has_pending_mid_turn_inputs)
        tock = send(agent.inject_event(TriggerEvent(EventType.TIMER, "tock")))
        await asyncio.wait_for(asyncio.gather(tick, tock), 30)
        release.set()
        await answered("twelfth")
        wanted = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh")
        wanted += ("eighth", "ninth", "tenth", "held up", "tick", "tock", "twelfth")
        said = "\n".join(text for role, text in told() if role == "user")
        assert [word for word in wanted if word not in said] == []


async def test_work_that_goes_on_is_neither_forgotten_nor_waited_for_in_vain(tmp_path):
    release, begun = asyncio.Event(), asyncio.Event()

    async def work() -> str:
        """Work for a while."""
        begun.set()
        await release.wait()
        return "the work is done"

    llm, moved = FedLLM(), []

    class _Moves(BaseOutputModule):
        async def write(self, content: str) -> None:
            pass

        def on_activity(self, activity_type: str, detail: str) -> None:
            if activity_type == "task_promoted":
                moved.append(detail)

    async with Terrarium() as engine, _set_at_the_end(release):
        config = _write_config(tmp_path, tool_format="bracket")
        creature = await engine.add_creature(config, pwd=str(tmp_path), llm=llm)
        other = await engine.add_creature(
            config, creature_id="bob", pwd=str(tmp_path), llm=FedLLM()
        )
        agent = creature.agent
        agent.add_tool(kt_tool(work, name="work"))
        agent.add_tool(
            kt_tool(work, name="paint", execution_mode=ExecutionMode.BACKGROUND)
        )
        agent.output_router.add_secondary(_Moves())
        service = LocalTerrariumService(engine)

        async def begins(text: str, call: str) -> asyncio.Task:
            begun.clear()
            llm.replies[text] = f"[/{call}][{call}/]"
            turn = asyncio.create_task(agent.run(text, raise_on_error=False))
            await asyncio.wait_for(begun.wait(), 30)
            return turn

        # Moved to the background right before a stop: said once, and still owed.
        turn = await begins("start", "work")
        (job,) = await service.list_jobs(creature.creature_id)
        assert await service.promote_job(creature.creature_id, job["job_id"])
        (beside,) = await service.list_jobs(creature.creature_id)
        assert (job["background"], beside["background"]) == (False, True)
        agent.interrupt()
        await turn
        settled = asyncio.create_task(agent.wait_until_settled())
        assert not agent.settled
        release.set()
        await asyncio.wait_for(settled, 30)
        assert "the work is done" in llm.requests[-1]
        assert len(moved) == 1

        # Stopped with a tool in the background: after a start nothing is owed.
        release.clear()
        await (await begins("paint it", "paint"))
        assert not agent.settled
        await creature.stop()
        await creature.start()
        await asyncio.wait_for(agent.run_until_settled("hello"), 30)

        # A question asked during a pause is answered after it.
        creature.pause()
        reply = ReplyCapture()
        deliver_direct(other, creature, "how much?", "group_send", reply=reply)
        answer = asyncio.create_task(answer_text(reply))
        await asyncio.sleep(0)
        assert not answer.done()
        creature.resume()
        assert "how much?" in await asyncio.wait_for(answer, 30)
