"""What a tool of the user answers when its own code goes wrong."""

import pytest

from kohakuterrarium.core.loader import ModuleLoader

TOOL = """from kohakuterrarium.modules.tool.base import BaseTool, ToolResult


class T(BaseTool):
    tool_name = "t"
    description = "d"

    async def _execute(self, args, **kwargs):
        {line}
"""


@pytest.mark.parametrize(
    "line, said, at",
    [
        ("return days", "NameError: name 'days' is not defined (t.py, line 9)", 9),
        ("return args['day']", "KeyError: 'day' (t.py, line 9)", 9),
        # A library falls over what the tool gave it: the line is still the tool's.
        ("return __import__('random').choice([])", "(t.py, line 9)", 9),
        # What the tool itself wants to say stays in its words.
        ("raise ValueError('no such week')", "no such week", 9),
    ],
)
async def test_a_mistake_is_told_with_its_place(tmp_path, line, said, at):
    file = tmp_path / "t.py"
    file.write_text(TOOL.format(line=line), encoding="utf-8")
    answer = await ModuleLoader().load_instance(str(file), "T").execute({})
    if said.startswith("("):
        assert answer.error.endswith(said)
    else:
        assert answer.error == said
    assert answer.metadata["mistake_line"] == at
