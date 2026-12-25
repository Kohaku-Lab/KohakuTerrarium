"""Which messages of a channel say that they were answered in a creature's own chat."""

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from tests.helpers.models.fed_llm import FedLLM
from tests.helpers.waiting import wait_until


async def test_only_an_answer_outside_the_channel_is_named(tmp_path):
    llm = FedLLM()
    async with Terrarium(pwd=str(tmp_path), session_dir=str(tmp_path)) as engine:
        config = AgentConfig(name="ren", tool_format="bracket")
        ren = await engine.add_creature(config, llm=llm, io="headless")
        service, graph = LocalTerrariumService(engine), ren.graph_id
        await service.add_channel(graph, "room")
        for way in ("listen", "send"):
            await service.wire_creature(graph, ren.creature_id, "room", way)

        async def say(text):
            await service.send_channel_message(graph, "room", text)

        async def answered():
            await wait_until(lambda: not ren.agent.is_processing)
            page = await service.channel_history_page(graph, "room", limit=50)
            whole = await service.channel_history(graph, "room", recorded=True)
            by = [{r["content"]: r.get("answered_by") for r in page["messages"]}]
            by.append({r["content"]: r.get("answered_by") for r in whole})
            assert by[0] == by[1]
            return {text: names for text, names in by[0].items() if names}

        async def asked(text):
            await wait_until(lambda: any(text in one for one in llm.requests))

        # Two messages in one turn: the line belongs under the last.
        first = llm.feed("one")
        await say("one")
        await asked("one")
        await say("two")
        await wait_until(lambda: ren.agent.waiting_events)
        for piece in ("a moment", None):
            first.put_nowait(piece)
        await asked("two")
        assert await answered() == {"two": ["ren"]}

        # Answered in the channel, although some words follow in the own chat.
        llm.replies["three"] = "[/send_channel]\n@@channel=room\nhere\n[send_channel/]"
        await say("three")
        await wait_until(lambda: len(llm.requests) == 4)
        assert await answered() == {"two": ["ren"]}

        # Stopped after the first words, before there was an answer.
        llm.replies["four"] = "let me see\n[/group_status]\n[group_status/]"
        llm.feed("group_status")
        await say("four")
        await asked("group_status")
        ren.agent.interrupt()
        assert await answered() == {"two": ["ren"]}

        # The end of a turn without a word.
        llm.feed("five").put_nowait(None)
        await say("five")
        await asked("five")
        assert await answered() == {"two": ["ren"]}

        # A new name of the channel changes nothing.
        await say("six")
        await asked("six")
        await wait_until(lambda: not ren.agent.is_processing)
        await service.rename_channel(graph, "room", "hall")
        page = await service.channel_history_page(graph, "hall", limit=50)
        named = [r["content"] for r in page["messages"] if r.get("answered_by")]
        assert named == ["two", "six"]
