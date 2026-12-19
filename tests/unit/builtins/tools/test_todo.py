"""Unit tests for the ``todo`` builtin tool and its argument checks."""

from pathlib import Path

import pytest

from kohakuterrarium.builtins.tools.todo import (
    BOARD_SERVICE,
    MAX_CONTENT_CHARS,
    MAX_ITEMS,
    NO_BOARD,
    UNCHANGED,
    TodoTool,
    count_text,
    parse_items,
    render_items,
)
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.llm.tools.build import build_tool_schemas
from kohakuterrarium.modules.tool.base import ExecutionMode, ToolContext
from kohakuterrarium.parsing.patterns import build_tool_args, content_arg_map_for


class Board:
    """Records what the tool does to the list."""

    def __init__(self, items=()):
        self.items = list(items)
        self.writes = 0
        self.listed = 0

    def current_items(self):
        return list(self.items)

    def replace_items(self, items):
        self.items = items
        self.writes += 1

    def note_listed(self):
        self.listed += 1


OLD = [{"content": "old step", "status": "in_progress"}]


def _context(board=None):
    services = {} if board is None else {BOARD_SERVICE: board}
    return ToolContext(
        agent_name="a", session=None, working_dir=Path("."), runtime_services=services
    )


async def _call(board, **args):
    return await TodoTool().execute(args, context=_context(board))


class TestReplace:
    async def test_a_call_replaces_the_whole_list(self):
        board = Board(OLD)
        result = await _call(
            board,
            items=[
                {"content": "a", "status": "completed"},
                {"content": "b", "status": "in_progress"},
                {"content": "c", "status": "pending"},
            ],
        )
        assert result.success
        assert result.output == (
            "To-do list saved: 3 items (1 in progress, 1 pending, 1 completed)."
        )
        assert [i["content"] for i in board.items] == ["a", "b", "c"]
        assert board.listed == 1

    async def test_an_empty_array_clears_the_list(self):
        board = Board(OLD)
        result = await _call(board, items=[])
        assert result.output == "To-do list cleared."
        assert board.items == [] and board.writes == 1

    async def test_text_formats_send_the_array_as_json(self):
        board = Board()
        body = '[{"content": "a", "status": "pending"}]'
        registry = Registry()
        registry.register_tool(TodoTool())
        args = build_tool_args(
            "todo", {}, body, content_arg_map=content_arg_map_for(registry)
        )
        assert args == {"items": body}
        assert (await _call(board, **args)).success
        assert board.items == [{"content": "a", "status": "pending"}]

    def test_another_tool_named_todo_keeps_the_default_content_argument(self):
        class OtherTodo(TodoTool):
            content_arg = None

        registry = Registry()
        registry.register_tool(OtherTodo())
        args_map = content_arg_map_for(registry)
        assert "todo" not in args_map
        assert build_tool_args("todo", {}, "body", content_arg_map=args_map) == {
            "content": "body"
        }

    async def test_background_calls_are_refused_and_leave_the_list_alone(self):
        board = Board(OLD)
        result = await _call(
            board,
            items=[{"content": "new", "status": "pending"}],
            run_in_background=True,
        )
        assert not result.success
        assert "run_in_background" in result.error
        assert board.items == OLD and board.writes == 0

    def test_extra_fields_are_dropped_and_lines_are_joined(self):
        assert parse_items(
            [{"content": " a\n  - [x] fake ", "status": "pending", "activeForm": "A"}]
        ) == [{"content": "a - [x] fake", "status": "pending"}]


class TestRejected:
    @pytest.mark.parametrize(
        ("items", "why"),
        [
            ("[{", "not valid JSON"),
            ('{"content": "a"}', "must be an array"),
            ({"content": "a", "status": "pending"}, "must be an array"),
            (["a"], r"items\[0\] must be an object"),
            ([{"status": "pending"}], r"items\[0\]\.content must be non-empty"),
            ([{"content": "  ", "status": "pending"}], r"items\[0\]\.content"),
            ([{"content": 3, "status": "pending"}], r"items\[0\]\.content"),
            ([{"content": "a"}], r"items\[0\]\.status must be one of pending"),
            ([{"content": "a", "status": "done"}], "got 'done'"),
            ([{"content": "a", "status": ["pending"]}], r"items\[0\]\.status"),
            (
                [{"content": "ok", "status": "pending"}, {"content": "b"}],
                r"items\[1\]\.status",
            ),
            (
                [{"content": "x" * (MAX_CONTENT_CHARS + 1), "status": "pending"}],
                f"has {MAX_CONTENT_CHARS + 1} characters; the limit is",
            ),
            (
                [{"content": "a", "status": "pending"}] * (MAX_ITEMS + 1),
                f"has {MAX_ITEMS + 1} entries; the limit is {MAX_ITEMS}",
            ),
        ],
    )
    async def test_a_bad_list_is_explained_and_changes_nothing(self, items, why):
        board = Board(OLD)
        result = await _call(board, items=items)
        assert not result.success
        with pytest.raises(ValueError, match=why):
            parse_items(items)
        assert result.error.endswith(UNCHANGED)
        assert board.items == OLD and board.writes == 0 and board.listed == 0

    async def test_the_list_under_another_name_is_not_read_as_a_read(self):
        board = Board(OLD)
        result = await _call(board, todos=[{"content": "a", "status": "pending"}])
        assert result.error == f"Pass the list as `items`, not todos. {UNCHANGED}"
        assert board.writes == 0

    def test_the_limits_themselves_are_accepted(self):
        full = [{"content": "x" * MAX_CONTENT_CHARS, "status": "pending"}] * MAX_ITEMS
        assert parse_items(full) == full


class TestRead:
    @pytest.mark.parametrize("args", [{}, {"items": None}, {"items": " "}])
    async def test_without_items_the_whole_list_comes_back(self, args):
        items = [{"content": f"s{i}", "status": "pending"} for i in range(MAX_ITEMS)]
        board = Board(items)
        result = await _call(board, _tool_call_id="c1", **args)
        assert result.output.splitlines() == render_items(items)
        assert board.writes == 0 and board.listed == 1

    async def test_an_empty_list_says_so(self):
        board = Board()
        assert (await _call(board)).output == "The to-do list is empty."
        assert board.listed == 0


class TestOwner:
    @pytest.mark.parametrize("context", [None, _context()])
    async def test_a_call_without_a_board_is_refused(self, context):
        result = await TodoTool().execute(
            {"items": [{"content": "a", "status": "pending"}]}, context=context
        )
        assert result.error == NO_BOARD


def test_schema_and_mode():
    tool = TodoTool()
    assert tool.execution_mode is ExecutionMode.DIRECT
    registry = Registry()
    registry.register_tool(tool)
    (schema,) = build_tool_schemas(registry)
    assert schema.name == "todo"
    assert set(schema.parameters["properties"]) == {"items"}
    assert schema.parameters.get("required", []) == []


def test_render_and_count():
    items = [
        {"content": "a", "status": "completed"},
        {"content": "b", "status": "in_progress"},
        {"content": "c", "status": "pending"},
    ]
    assert render_items(items) == ["- [x] a", "- [~] b", "- [ ] c"]
    assert count_text(items) == "1 in progress, 1 pending, 1 completed"
    assert count_text([]) == ""
