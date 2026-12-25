from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.user_commands import get_builtin_user_command
from kohakuterrarium.modules.user_command.base import UserCommandContext

PLAIN, CLI, TUI = "Ctrl+C             Quit", "Ctrl+R", "F2"
CLI_PICKER, TUI_PICKER = "Tab / Shift+Tab", "Ctrl+S"
EVERY = (PLAIN, CLI, TUI, CLI_PICKER, TUI_PICKER)


@pytest.mark.parametrize(
    "surface, keys",
    [
        ("plain", {PLAIN}),
        ("cli", {CLI, CLI_PICKER}),
        ("tui", {PLAIN, TUI, TUI_PICKER}),
        ("", set(EVERY)),
    ],
)
async def test_help_lists_the_keys_that_work_where_it_was_typed(surface, keys):
    context = UserCommandContext(
        input_module=SimpleNamespace(surface=surface), extra={"command_registry": {}}
    )
    result = await get_builtin_user_command("help").execute("", context)
    assert {key for key in EVERY if key in result.output} == keys
