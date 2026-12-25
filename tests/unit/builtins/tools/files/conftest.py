"""One creature at work in a folder, for the file tools."""

import pytest

from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.utils.file.guard import FileReadState


@pytest.fixture
def context(tmp_path):
    return ToolContext(
        agent_name="a",
        session=None,
        working_dir=tmp_path,
        file_read_state=FileReadState(),
    )


@pytest.fixture
def run(context):
    """Run a tool with these arguments."""
    return lambda tool, **args: tool.execute(args, context=context)
