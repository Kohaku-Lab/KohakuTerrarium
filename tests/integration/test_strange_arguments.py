"""Integration test for calls whose arguments are not written as the tools ask.

What is plainly meant is done at the first call, in every tool format and inside a
sub-agent; where a file could be damaged, nothing happens and the answer says why.
"""

import pytest
import yaml

from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

_TOOLS = ("read", "write", "edit", "multi_edit", "bash")
_SHOP = "LIMIT = 10\nNAMES = []\nLIMIT = 10\n"


def _config(tool_format):
    tools = [{"name": name, "type": "builtin"} for name in _TOOLS]
    helper = {"name": "helper", "type": "custom", "tools": ["read"]}
    return {
        "name": "clerk",
        "system_prompt": "You work.",
        "controller": {"tool_format": tool_format},
        "tools": tools,
        "subagents": [{**helper, "system_prompt": "Help."}],
        "input": {"type": "none"},
        "output": {"type": "none"},
    }


def _entry(tool_format, match, *calls):
    if tool_format == "native":
        return ScriptEntry(match=match, calls=calls)
    blocks = []
    for name, args in calls:
        lines = [f"@@{key}={'' if v is None else v}" for key, v in args.items()]
        blocks.append("\n".join([f"[/{name}]", *lines, f"[{name}/]"]))
    return ScriptEntry("\n".join(blocks), match=match)


@pytest.mark.parametrize("tool_format", ["native", "bracket"])
async def test_what_is_meant_is_done_at_the_first_call(tmp_path, tool_format):
    shop = tmp_path / "the shop.py"
    shop.write_text(_SHOP, "utf-8")
    (tmp_path / "clerk").mkdir()
    config = yaml.safe_dump(_config(tool_format))
    (tmp_path / "clerk" / "config.yaml").write_text(config, "utf-8")
    edits = '[{"old_string": "NAMES = []", "new_string": "NAMES = [1]"}]'
    llm = ScriptedLLM(
        [
            _entry(
                tool_format,
                "look",
                ("read", {"file_path": '"the shop.py"', "offset": "1", "limit": None}),
                ("helper", {"prompt": "count the names", "run_in_background": "no"}),
            ),
            _entry(
                tool_format,
                "count the names",
                ("read", {"filePath": "'the shop.py'", "limit": "2"}),
            ),
            _entry(
                tool_format,
                "change it",
                (
                    "multi_edit",
                    {"path": "the shop.py", "edits": edits, "strict": "yes"},
                ),
                ("bash", {"command": "echo it-$((40+2))-ran", "cwd": str(tmp_path)}),
            ),
            _entry(
                tool_format,
                "break it",
                ("write", {"path": "the shop.py", "words": "all of it"}),
                (
                    "edit",
                    {
                        "path": "the shop.py",
                        "old": "LIMIT = 10",
                        "new": "LIMIT = 20",
                        "replace_all": "false",
                    },
                ),
                ("edit", {"path": "the shop.py", "old": "NAMES = [1]"}),
                (
                    "edit",
                    {
                        "path": "the shop.py",
                        "old": "2\tNAMES = [1]",
                        "new": "2\tNAMES = [2]",
                    },
                ),
                ("bash", {"command": "rm *.py", "cwd": "/somewhere"}),
            ),
            ScriptEntry("Done."),
        ]
    )

    async with Terrarium() as engine:
        creature = await engine.add_creature(
            str(tmp_path / "clerk"), pwd=str(tmp_path), llm=llm
        )

        async def answers(text):
            """What the model got back for the calls of one turn."""
            before = len(llm.call_log)
            await creature.agent.run(text, timeout=60)
            await creature.agent.wait_until_settled()
            return "\n".join(
                str(one["content"])
                for call in llm.call_log[before:]
                for one in call
                if one["role"] != "system"
            )

        seen = await answers("look")
        assert "1\tLIMIT = 10" in seen and "2\tNAMES = []" in seen
        assert "count the names" in seen and "Error" not in seen

        told = await answers("change it")
        assert "Error" not in told and "it-42-ran" in told
        changed = _SHOP.replace("[]", "[1]")
        assert shop.read_text("utf-8") == changed

        told = await answers("break it")
        assert shop.read_text("utf-8") == changed
        assert "write needs `content`" in told and "2 times" in told
        assert "`new` is missing" in told and "line numbers in front" in told
        assert "no `cwd`" in told
