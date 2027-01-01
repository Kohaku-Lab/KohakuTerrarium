"""What a creature reads of the way a message came, and what stays unsaid."""

from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.core.incoming.readers import who_reads
from kohakuterrarium.core.incoming.ways import ALONG
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.output import OutputRecorder

DRUM = {"name": "Drum", "says": {"Drum": "[Drum: +beat]"}}
# The same with a word more, and what became of it with another name.
DRUM_LATER = {"name": "Drum", "says": {"Drum": "[Drum: +beat :new:]"}}
BASS = {"name": "Drum", "as": "Bass", "says": {"Drum": "[Drum: Bass]"}}
PHONE = {"name": "KT", "by": "phone"}
OTHERS = "[Others write there.]"
ROOM = {"name": "#a", "says": {"#a": "[#a: a room]", "others": OTHERS}}
HALL = {"name": "#b", "says": {"#b": "[#b: a hall]", "others": OTHERS}}
EVE = HALL | {"others": {"asked": ["eve"], "user": False}}


async def _read(agent, way=None, text="hi"):
    """What the model reads beside ``text``."""
    await agent.inject_input(text, way=way)
    content = agent.llm.last_messages[-1]["content"]
    assert content.endswith(text)
    return content.removesuffix(text).strip()


async def _wake(agent, *ways):
    event = TriggerEvent(EventType.TIMER, content="wake", context={ALONG: list(ways)})
    await agent.inject_event(event)
    return agent.llm.last_messages[-1]["content"].partition("[timer]")[0].strip()


async def test_a_way_is_said_once_and_costs_nothing_while_it_stays(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    agent = Agent(
        AgentConfig(name="a", system_prompt="s"),
        llm=ScriptedLLM(["ok"]),
        input_module=NoneInput(),
        output_module=OutputRecorder(),
    )
    agent.attach_session_store(store)
    async with agent:
        # The page, a phone and a terminal are one way.
        assert await _read(agent) == ""
        assert await _read(agent, PHONE) == ""
        assert await _read(agent, DRUM) == "[Drum: +beat]"
        assert await _read(agent, DRUM) == ""
        assert await _read(agent) == "[KT]"
        assert await _read(agent, PHONE) == ""
        assert await _read(agent, DRUM) == "[Drum]"

        # It is told again when it is something else now, not for a word more.
        assert await _read(agent, DRUM_LATER) == ""
        assert await _read(agent, BASS) == "[Drum: Bass]"
        assert await _read(agent, BASS) == ""
        assert await _read(agent, DRUM) == "[Drum: +beat]"

        # Words of others change nothing about the way of the user.
        assert await _wake(agent, ROOM) == f"[#a: a room]\n{OTHERS}"
        assert await _wake(agent, ROOM, HALL) == "[#b: a hall]"
        assert await _wake(agent, HALL) == ""
        assert await _read(agent, DRUM) == ""

        # Another answer is no change of the way, and another wording keeps the mark.
        await agent.regenerate_last_response()
        assert "[KT]" not in agent.llm.last_messages[-1]["content"]
        assert await _read(agent) == "[KT]"
        await agent.edit_and_rerun(-1, "hey", user_position=12)
        assert agent.llm.last_messages[-1]["content"] == "[KT]\n\nhey"
        assert await _read(agent, DRUM) == "[Drum]"

        # A compaction takes it out of the context: said again when it is used.
        agent.compact_manager.config.keep_recent_turns = 1
        for _ in range(3):
            assert await _read(agent, DRUM) == ""
        assert agent.compact_manager.trigger_compact()
        await agent.compact_manager.wait_for_current()
        assert "Drum" not in str(agent.llm.last_messages)
        assert await _read(agent) == ""
        assert await _read(agent, DRUM) == "[Drum: +beat]"
        assert await _wake(agent, HALL) == f"[#b: a hall]\n{OTHERS}"

        # Who reads along holds for the turn, and for those that its jobs open.
        assert "eve asked at #b" in (await _wake(agent, EVE), who_reads(agent))[1]
        done = TriggerEvent(EventType.TOOL_COMPLETE, content="built", job_id="job_1")
        await agent.inject_event(done)
        assert "eve asked at #b" in who_reads(agent)
        assert await _read(agent, DRUM) == "" and who_reads(agent) == ""

        # So does a harness that cut its own context.
        agent.repeat_notes()
        assert await _read(agent, DRUM) == "[Drum: +beat]"
        assert await _read(agent, DRUM) == ""
        assert await _wake(agent, ROOM) == f"[#a: a room]\n{OTHERS}"
    rows = [e.get("way") for e in store.get_events("a") if e["type"] == "user_input"]
    assert rows[:4] == [None, "phone", "Drum", "Drum"]
    store.close()
