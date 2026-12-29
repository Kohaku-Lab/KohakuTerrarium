"""The words of creatures reach a client together, and a client that reads the history
in between has each of them once."""

import asyncio

import pytest

from kohakuterrarium.studio.node.attach.gathered_text import (
    GATHER_SECONDS,
    GatheredText,
)
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from tests.helpers.creatures.chat_page import ChatPage

CREATURE = "name: {name}\nsystem_prompt: You write.\ninput: {{type: none}}\n"
WORDS = " ".join(f"word{n}" for n in range(300))


def _joined(page: dict, frames: list[dict], name: str) -> str:
    """What a client shows that has read ``page`` and gets ``frames``."""
    live = page["live"]
    kinds = ("text", "text_chunk")
    said = [e["content"] for e in page["events"] if e.get("type") in kinds]
    later = [
        frame["content"]
        for frame in frames
        if frame["type"] == "text"
        and frame["source"] == name
        and not frame.get("restated")
        and frame["log_position"] > live["position"]
    ]
    return "".join([*said, live["text"], *later])


@pytest.mark.parametrize("groups", [False, True])
async def test_a_client_that_reads_while_two_write_has_every_word_once(
    tmp_path, groups
):
    async with Terrarium(
        pwd=str(tmp_path), session_dir=str(tmp_path / "sessions")
    ) as engine:
        service = LocalTerrariumService(engine)
        writers, graph = [], None
        for name in ("ada", "bob"):
            folder = tmp_path / name
            folder.mkdir()
            (folder / "config.yaml").write_text(CREATURE.format(name=name), "utf-8")
            answer = ScriptEntry(WORDS, delay_per_chunk=0.002, chunk_size=5)
            writers.append(
                await engine.add_creature(
                    str(folder), graph=graph, llm=ScriptedLLM([answer])
                )
            )
            graph = writers[0].graph_id
        page = ChatPage(service, writers[0], groups=groups)
        reads = []
        clock = asyncio.get_running_loop().time
        begun = clock()
        async with asyncio.timeout(60):
            while not page.of_type("session_info"):
                await asyncio.sleep(0.01)
            turns = [asyncio.create_task(one.agent.run("go")) for one in writers]
            while not all(turn.done() for turn in turns):
                for one in writers:
                    read = await service.chat_history_page(one.creature_id)
                    reads.append((one.name, read))
                await asyncio.sleep(0.03)
            while len(page.of_type("processing_end")) < 2:
                await asyncio.sleep(0.01)
            spent = clock() - begun
            for one in writers:
                read = await service.chat_history_page(one.creature_id)
                reads.append((one.name, read))
        await page.leave()

        assert any(0 < len(read["live"]["text"]) < len(WORDS) for _, read in reads)
        for name, read in reads:
            assert _joined(read, page.frames, name) == WORDS
        # The texts leave some times a second, and before every other frame; a frame of
        # one writer that is cut by a read of the history has a second part.
        texts = len(page.of_type("text"))
        leavings = spent / GATHER_SECONDS + 1 + len(page.frames) - texts
        assert texts <= 2 * leavings + len(reads)
        if groups:
            assert page.messages < len(page.frames)


async def test_the_first_word_goes_at_once_and_no_frame_overtakes_another():
    port: asyncio.Queue = asyncio.Queue()
    texts = GatheredText(port)
    first, second, third = ({"type": "text", "content": c} for c in "abc")
    end = {"type": "processing_end"}
    texts.put_nowait(first)
    assert port.get_nowait() is first
    texts.put_nowait(second)
    assert port.empty() and texts.waits(second)
    texts.put_nowait(end)
    assert [port.get_nowait(), port.get_nowait()] == [second, end]
    texts.put_nowait(third)
    async with asyncio.timeout(30):
        assert await port.get() is third
    assert not texts.waits(third)
