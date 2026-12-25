"""Arguments as a model wrote them, and as the tool gets them."""

import html
import json

import pytest

import kohakuterrarium as kt
from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.builtins.tools.canvas.tool import CanvasTool
from kohakuterrarium.builtins.tools.files.multi_edit import MultiEditTool
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.tools.settle import settle_arguments, settled_call
from kohakuterrarium.parsing import (
    BRACKET_FORMAT,
    XML_FORMAT,
    ParserConfig,
    StreamParser,
    ToolCallEvent,
)

EDITS = [{"find": "a [b] c", "replace": '<p class="x">'}]


def _call(text, tool, tool_format=BRACKET_FORMAT):
    """The call a creature would start for ``text``."""
    registry = Registry()
    registry.register_tool(tool)
    parser = StreamParser(
        ParserConfig(known_tools={tool.tool_name}, tool_format=tool_format)
    )
    events = [*parser.feed(text), *parser.flush()]
    (call,) = [event for event in events if isinstance(event, ToolCallEvent)]
    return settled_call(call, registry)


class TestTextCalls:
    def test_edits_of_canvas_arrive_as_a_list(self):
        edits = json.dumps(EDITS)
        call = _call(f"[/canvas]@@pearl=w1\n@@edits={edits}\n[canvas/]", CanvasTool())
        assert call.args == {"pearl": "w1", "edits": EDITS}

    def test_an_xml_attribute_carries_json_with_entities(self):
        edits = html.escape(json.dumps(EDITS))
        call = _call(
            f'<canvas pearl="w1" edits="{edits}"></canvas>',
            CanvasTool(),
            XML_FORMAT,
        )
        assert call.args == {"pearl": "w1", "edits": EDITS}

    def test_edits_of_multi_edit_arrive_as_a_list(self):
        edits = [{"old": "x", "new": "y"}]
        call = _call(
            f"[/multi_edit]@@path=a.py\n@@edits={json.dumps(edits)}\n[multi_edit/]",
            MultiEditTool(),
        )
        assert call.args == {"path": "a.py", "edits": edits}

    def test_without_a_registry_the_call_is_unchanged(self):
        call = ToolCallEvent(name="canvas", args={"edits": "[]"})
        assert settled_call(call, None) is call


class TestSettleArguments:
    SCHEMA = {
        "properties": {
            "rows": {"type": "array"},
            "spec": {"anyOf": [{"type": "object"}, {"type": "null"}]},
            "either": {"type": ["array", "string"]},
            "text": {"type": "string"},
            "loose": {},
        }
    }

    @pytest.mark.parametrize(
        "args",
        [
            {"rows": "one, two"},
            {"rows": '{"a": 1}'},
            {"rows": "[1, 2"},
            {"either": "[1]"},
            {"text": "[1]"},
            {"loose": "[1]"},
            {"unknown": "[1]"},
            {"rows": "[1", "content": "and prose"},
        ],
    )
    def test_other_text_is_left_for_the_tool(self, args):
        assert settle_arguments(args, self.SCHEMA) == (args, "")

    def test_values_of_the_wanted_type_are_read_and_the_given_args_kept(self):
        args = {"rows": "```json\n[1, 2]\n```", "spec": " {} ", "text": "[1]"}
        decoded, _ = settle_arguments(args, self.SCHEMA)
        assert decoded == {"rows": [1, 2], "spec": {}, "text": "[1]"}
        assert args["rows"].startswith("```json")

    def test_the_body_of_a_tool_that_takes_one_is_not_read_as_json(self):
        schema = {"properties": {"rows": {"type": "array"}, "content": {}}}
        args = {"rows": "[1,", "content": "2]"}
        assert settle_arguments(args, schema) == (args, "")

    def test_a_native_value_stays(self):
        assert settle_arguments({"rows": [1]}, self.SCHEMA)[0] == {"rows": [1]}


def _settled(tool, args):
    registry = Registry()
    registry.register_tool(get_builtin_tool(tool))
    return settled_call(ToolCallEvent(tool, args), registry)


_EDIT = {"old": "x", "new": "y"}


@pytest.mark.parametrize(
    "tool, wrote, meant",
    [
        # Numbers, yes and no, lists as text; null and "" for "not given".
        ("read", {"path": "a", "offset": "10", "limit": None}, {"offset": 10}),
        ("read", {"path": "a", "offset": 10.0, "limit": ""}, {"offset": 10}),
        ("grep", {"path": "a", "pattern": "x", "limit": "1,000"}, {"limit": 1000}),
        (
            "glob",
            {"path": "a", "pattern": "x", "gitignore": "No"},
            {"gitignore": False},
        ),
        (
            "edit",
            {"path": "a", **_EDIT, "replace_all": "false"},
            {"replace_all": False},
        ),
        ("multi_edit", {"path": "a", "edits": str([_EDIT])}, {"edits": [_EDIT]}),
        ("multi_edit", {"path": "a", "edits": _EDIT}, {"edits": [_EDIT]}),
        ("multi_edit", {"path": "a", **_EDIT}, {"edits": [_EDIT]}),
        ("notebook_edit", {"path": "a", "cell_id": 3}, {"cell_id": "3"}),
        ("canvas", {"path": "a", "wait_for": "go, stop"}, {"wait_for": ["go", "stop"]}),
        ("ask", {"title": "a", "then": "git add a, b"}, {"then": ["git add a, b"]}),
        ("search_history", {"query": "a", "scope": "Raw"}, {"scope": "raw"}),
        ("search_history", {"query": "a", "before": 20}, {"before": 10}),
        # What stands around a path.
        ("read", {"path": ' "C:/a b.txt"\n'}, {"path": "C:/a b.txt"}),
        ("web_fetch", {"url": "<https://a.b/>"}, {"url": "https://a.b/"}),
        # Other names.
        ("write", {"filePath": "a", "text": "x"}, {"path": "a", "content": "x"}),
        (
            "edit",
            {"file_path": "a", "old_string": "x", "new_string": "y"},
            {"path": "a", **_EDIT},
        ),
        (
            "memory",
            {"action": "edit", "name": "a", **_EDIT},
            {"old": "x", "content": "y"},
        ),
        ("mcp_call", {"server_name": "a", "name": "b"}, {"server": "a", "tool": "b"}),
        ("web_search", {"content": "a"}, {"query": "a"}),
        ("computer_do", {"actions": "[]"}, {"steps": []}),
        ("read", {"arguments": {"path": "a"}}, {"path": "a"}),
    ],
)
def test_what_is_plain_is_put_right(tool, wrote, meant):
    call = _settled(tool, dict(wrote))
    assert call.fault == ""
    kept = {k: v for k, v in wrote.items() if k in ("path", "pattern", "query")}
    assert {k: call.args[k] for k in meant} == meant
    assert {**kept, **meant}.items() <= call.args.items()
    assert None not in call.args.values() and "" not in call.args.values()


@pytest.mark.parametrize(
    "tool, wrote, named",
    [
        # An empty file, a lost text or another folder would be what comes of these.
        ("write", {"path": "a", "content": None}, "`content`"),
        ("write", {"path": "a", "words": "x"}, "`words`"),
        ("write", {"path": "a", "content": {"b": 1}}, "`content`"),
        ("write", {"path": "a", "content": 1.10}, "`content`"),
        ("write", {"path": "a", "content": "x", "append": True}, "`append`"),
        ("bash", {"command": "rm -r build", "cwd": "/tmp"}, "`cwd`"),
        ("bash", {"command": ["ls", "-l"]}, "`command`"),
        ("bash", {"command": "ls", "timeout": "30s"}, "`timeout`"),
        ("grep", {"pattern": "x", "limit": "all"}, "`limit`"),
        ("multi_edit", {"path": "a", "edits": "[{"}, "`edits`"),
        ("read", {"file": "a", "folder": "b"}, "`path`"),
    ],
)
def test_what_is_not_plain_is_answered_with_how_to_write_it(tool, wrote, named):
    call = _settled(tool, wrote)
    assert named in call.fault and tool in call.fault


@pytest.mark.parametrize(
    "tool, args",
    [
        ("edit", {"path": "a", "old": " 1\\n", "new": "", "diff": ""}),
        ("multi_edit", {"path": "a", "edits": [{"old": "x", "content": "y"}]}),
        ("multi_edit", {"path": "a", "edits": [{"old": "x", "new": True}]}),
        ("write", {"path": "a", "content": '"x"'}),
        ("mcp_connect", {"name": "a", "command": "npx", "args": "-y pkg"}),
        ("mcp_call", {"server": "a", "tool": "b", "args": {"c": None, "d": "1"}}),
        ("canvas", {"action": "make", "content": "x", "filename": "a.py"}),
    ],
)
def test_what_is_no_mistake_or_not_plain_to_the_tool_stays(tool, args):
    call = _settled(tool, args)
    assert (call.args, call.fault) == (args, "")


def test_a_tool_of_the_user_is_settled_but_never_answered_for():
    @kt.tool
    def pay(amount: int, path: str, note: str = "none"):
        """Pay."""

    registry = Registry()
    registry.register_tool(pay)
    wrote = {"amount": "5", "file_path": "'a'", "note": None, "cwd": "/tmp"}
    call = settled_call(ToolCallEvent("pay", wrote), registry)
    assert (call.args, call.fault) == ({"amount": 5, "path": "'a'", "cwd": "/tmp"}, "")
    call = settled_call(ToolCallEvent("pay", {"amount": "much"}), registry)
    assert (call.args, call.fault) == ({"amount": "much"}, "")


@pytest.mark.parametrize(
    "odd",
    [
        {"type": 5, "anyOf": None},
        {"type": [{}], "enum": "a"},
        {"type": "array", "items": ["string"]},
        {"type": "file"},
        None,
    ],
)
def test_an_odd_schema_of_a_users_tool_does_not_end_the_turn(odd):
    schema = {"properties": {"a": odd}, "required": True}
    for value in ("1", None, [1], {"b": 1}, 1.5):
        settled, fault = settle_arguments({"a": value, "b": "x"}, schema)
        assert settled["b"] == "x" and fault == ""
