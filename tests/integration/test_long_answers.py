"""Integration test for answers of tools that are too long for a conversation.

None fills the window of the model, and none loses anything: each says how to see
what was left out, and doing that works.
"""

import re

import yaml

from kohakuterrarium.core.conversation.text_size import closer_tokens
from kohakuterrarium.modules.tool.base import ExecutionMode, ToolResult
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

_CONFIG = {
    "name": "reader",
    "system_prompt": "You read.",
    "controller": {"tool_format": "native"},
    "tools": [{"name": name, "type": "builtin"} for name in ("bash", "read", "grep")],
    "subagents": [
        {
            "name": "tester",
            "type": "custom",
            "tools": ["bash"],
            "system_prompt": "Test.",
        }
    ],
    "input": {"type": "none"},
    "output": {"type": "none"},
    "pwd_guard": "block",
}
_FAILING = "for i in $(seq 40000); do echo step $i; done | cat; echo 2 failed: test_box; exit 1"


class _Table:
    """A tool of a plugin that is not made with the base class of KT."""

    tool_name = "table"
    description = "Rows of a table."
    execution_mode = ExecutionMode.DIRECT

    async def execute(self, args, context=None):
        return ToolResult(output="\n".join(f"第 {i} 列：水面下" for i in range(30_000)))


async def test_a_long_answer_is_cut_and_the_rest_is_found(tmp_path):
    lines = [f"line {i}: " + "word " * 12 for i in range(1, 4001)]
    (tmp_path / "long.txt").write_text("\n".join(lines), "utf-8")
    (tmp_path / "reader").mkdir()
    (tmp_path / "reader" / "config.yaml").write_text(yaml.safe_dump(_CONFIG), "utf-8")
    first = [
        ("bash", {"command": _FAILING, "timeout": 60}),
        ("table", {}),
        ("read", {"path": "long.txt", "limit": 4000}),
        ("tester", {"task": "run the tests"}),
    ]
    llm = ScriptedLLM(
        [
            ScriptEntry(match="look at all", calls=first),
            ScriptEntry(match="run the tests", calls=first[:1]),
            ScriptEntry("Seen."),
        ]
    )

    async def asked(text: str, settled: bool = True) -> dict[str, str]:
        """The answers to the calls of one turn, by the name of the tool."""
        await creature.agent.run(text, timeout=90)
        if settled:
            await creature.agent.wait_until_settled()
        turn, begins = next(
            (call, at)
            for call in reversed(llm.call_log)
            for at, one in enumerate(call)
            if one["role"] == "user" and text in str(one["content"])
        )
        said = [one for one in turn[begins:] if one["role"] == "tool"]
        return {one["name"]: one["content"] for one in said}

    async with Terrarium() as engine:
        creature = await engine.add_creature(
            str(tmp_path / "reader"), pwd=str(tmp_path), llm=llm
        )
        creature.agent.add_tool(_Table())
        seen = await asked("look at all")
        for answer in seen.values():
            assert closer_tokens(answer) < 26_000 and len(answer.encode()) < 100_000

        # A failed command shows its error and the end of its output, to a sub-agent too.
        assert "exited with code 1" in seen["bash"]
        assert seen["bash"].rstrip().endswith("2 failed: test_box")
        inner = next(
            str(call[-1]["content"])
            for call in llm.call_log
            if call[-1]["role"] == "tool" and "run the tests" in str(call[1]["content"])
        )
        assert "exited with code 1" in inner and "2 failed: test_box" in inner

        # What was left out is where the answer says, though the folder is closed.
        named = re.search(r"All of it is in (.+?): .*offset=(\d+)", seen["table"])
        path, at = named.groups()
        steps = re.search(r"All of it is in (.+?): ", seen["bash"])[1]
        goes_on = int(re.search(r"offset=(\d+) goes on", seen["read"])[1])
        assert (
            seen["read"].count("\n") > 1000 and lines[goes_on - 1] not in seen["read"]
        )
        llm.script += [
            ScriptEntry(
                match="and the rest",
                calls=[
                    ("read", {"path": path, "offset": int(at), "limit": 3}),
                    ("grep", {"pattern": "step 20000$", "path": steps}),
                ],
            ),
            ScriptEntry(
                match="go on reading",
                calls=[("read", {"path": "long.txt", "offset": goes_on, "limit": 1})],
            ),
            ScriptEntry(
                match="serve it",
                calls=[
                    (
                        "bash",
                        {"command": "echo up; sleep 60", "run_in_background": True},
                    )
                ],
            ),
            ScriptEntry("Seen."),
        ]
        rest = await asked("and the rest")
        assert f"第 {int(at) - 1} 列：水面下" in rest["read"]
        assert "step 20000" in rest["grep"]
        assert lines[goes_on - 1] in (await asked("go on reading"))["read"]

        # So is what a command has written that still runs.
        creature.agent.executor.start_seconds = 0.5
        serving = (await asked("serve it", settled=False))["bash"]
        file = re.search(r"Its output so far \((.+?)\)", serving)[1]
        llm.script += [
            ScriptEntry(match="how is it", calls=[("read", {"path": file})]),
            ScriptEntry("Seen."),
        ]
        assert (
            (await asked("how is it", settled=False))["read"].rstrip().endswith("\tup")
        )
