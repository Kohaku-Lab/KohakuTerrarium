"""A creature's notes through compaction, edits, branches, the user and resume."""

import json
from pathlib import Path
from typing import Any

from kohakuterrarium.core.notes.model import CREATURE, USER
from kohakuterrarium.core.notes.render import AFTER_SUMMARY, END
from kohakuterrarium.core.notes.store import notes_of
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM

SUMMARY = "SUMMARY-FROM-SCRIPT"
KEY = "sk-" + "a1B2" * 8


class NativeNotesLLM(ScriptedLLM):
    """Turns a scripted ``CALL {json}`` into a native call of the notes tool."""

    provider_name = "scripted"
    last_tool_calls = ()

    async def chat(self, messages, **kwargs):
        text = "".join([part async for part in super().chat(messages, **kwargs)])
        self.last_tool_calls = []
        if text.startswith("CALL "):
            self.last_tool_calls = [
                NativeToolCall(
                    id=f"n{self.call_count}", name="notes", arguments=text[5:]
                )
            ]
        else:
            yield text


def _native(**args: str) -> str:
    return "CALL " + json.dumps(args)


def _bracket(content: str = "", **args: str) -> str:
    lines = "".join(f"@@{key}={value}\n" for key, value in args.items())
    return f"[/notes]\n{lines}{content}\n[notes/]"


def _texts(agent: Any) -> dict[str, str]:
    return {name: note.text for name, note in notes_of(agent).current().items()}


def _request(llm: ScriptedLLM) -> str:
    return json.dumps(llm.call_log[-1][1:], default=str, ensure_ascii=False)


async def _compact(agent: Any, summaries: ScriptedLLM) -> str:
    manager = agent.compact_manager
    manager._llm = summaries
    manager._last_compact_time = 0
    assert manager.trigger_compact()
    await manager.wait_for_current()
    (summary,) = [
        message.content
        for message in agent.controller.conversation.get_messages()
        if SUMMARY in str(message.content)
    ]
    return summary


async def exercise_notes(root: Path, tool_format: str) -> None:
    """Drive one creature that lists no tools through the life of its notes."""
    call = _native if tool_format == "native" else _bracket
    folder = root / tool_format
    folder.mkdir(parents=True)
    config = folder / "config.yaml"
    config.write_text(
        f"name: keeper\ntool_format: {tool_format}\nsystem_prompt: You work.\n"
        "tools: []\ninput: {type: none}\noutput: {type: none}\n"
        "compact: {keep_recent_turns: 1, cooldown_seconds: 0}\n",
        encoding="utf-8",
    )
    llm = NativeNotesLLM(
        [
            call(action="write", name="plan", content=f"NOTE-ONE\nkey {KEY}"),
            "saved",
            "two",
            "three",
            "four",
            call(action="write", name="plan", content="NOTE-TWO"),
            "saved",
        ]
        + ["ok"] * 5
        + [call(action="write", name="wish", content="MINE"), "seen"]
        + ["ok"] * 20
    )
    summaries = ScriptedLLM([SUMMARY] * 10)
    async with Terrarium(session_dir=folder / "sessions") as engine:
        creature = await engine.add_creature(str(config), llm=llm, pwd=folder)
        service = LocalTerrariumService(engine)
        agent = creature.agent
        assert "notes" in agent.registry.list_tools()
        for turn in range(1, 6):
            assert (await creature.run(f"turn {turn}", timeout=5)).ok
        assert _texts(agent) == {"plan": "NOTE-TWO"}
        noted = [
            event["text"]
            for event in agent.session_store.get_events("keeper")
            if event["type"] == "note_changed"
        ]
        assert noted == ["NOTE-ONE\nkey sk-a...[masked]", "NOTE-TWO"]

        # What the user changes while nothing runs is saved at once.
        assert (
            await service.patch_scratchpad(creature.creature_id, {"wish": "SHORT"})
        )["wish"] == "SHORT"

        # The notes of the summarized turns stand behind the summary; the newer
        # write stays where the creature made it. A text format records no source
        # turns: its summary has the notes as they are and stays on its branch.
        summary = await _compact(agent, summaries)
        assert f"{SUMMARY}\n\n{AFTER_SUMMARY}" in summary and summary.endswith(END)
        native = tool_format == "native"
        assert ("NOTE-ONE" in summary) == native == ("NOTE-TWO" not in summary)
        assert KEY not in summary and "SHORT" in summary

        # Turn 5 again: the note of the replaced turn is gone, the rest holds.
        await service.edit_message(
            creature.creature_id, -1, "turn 5 differently", turn_index=5
        )
        assert _texts(agent)["plan"].startswith("NOTE-ONE")
        request = _request(llm)
        assert "NOTE-TWO" not in request and "NOTE-ONE" in request
        assert (SUMMARY in request) == native == ("SHORT" in request)
        await agent.select_branch(5, 1)
        assert _texts(agent)["plan"] == "NOTE-TWO"
        await agent.select_branch(5, 2)
        assert _texts(agent)["plan"].startswith("NOTE-ONE")

        # The next summary is written without the notes and gets them anew.
        for turn in range(6, 9):
            await creature.run(f"turn {turn}", timeout=5)
        before = len(summaries.call_log)
        summary = await _compact(agent, summaries)
        asked = str(summaries.call_log[before:])
        assert AFTER_SUMMARY not in asked and (SUMMARY in asked) == native
        assert summary.count(AFTER_SUMMARY) == 1 and summary.count("NOTE-ONE") == 1

        # The creature does not write over a change of the user it has not seen.
        note = notes_of(agent).write("wish", "LONGER", USER)
        while "MINE" not in _request(llm):
            await creature.run("write it", timeout=5)
        assert _texts(agent)["wish"] == "LONGER"
        assert "LONGER" in _request(llm)
        assert notes_of(agent).has_seen(note)
        assert notes_of(agent).write("wish", "MINE", CREATURE)
        kept = _texts(agent)
        path = Path(agent.session_store.path)

    async with await Terrarium.resume(str(path), llm=ScriptedLLM(["back"])) as engine:
        restored = engine.list_creatures()[0]
        assert _texts(restored.agent) == kept
        assert (await restored.run("and now?", timeout=5)).ok
        request = _request(restored.agent.llm)
        assert AFTER_SUMMARY in request and "NOTE-TWO" not in request
        # The notes behind a restored summary are recognized as such.
        await restored.run("and then?", timeout=5)
        again = ScriptedLLM([SUMMARY] * 5)
        summary = await _compact(restored.agent, again)
        assert AFTER_SUMMARY not in str(again.call_log)
        assert summary.count(AFTER_SUMMARY) == 1
