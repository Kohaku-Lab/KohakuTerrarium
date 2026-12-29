"""The tests themselves: none counts on a fast computer.

``tests/README.md``, "On a slow machine", says what to write instead.
"""

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

TESTS = Path(__file__).parents[2]
# A file without any of these has none of the patterns.
MAY_COUNT = re.compile(
    r"timeout=[1-9](\.\d+)?\b|(wait_|finish_within|\)).*, [1-9](\.\d+)?\)"
    r"|asyncio\.timeout\([1-9]|^\s+[1-9](\.\d+)?,?$| - \w+ < \d(\.\d+)?\b"
    r"|sleep\(.*\)\n+\s+assert ",
    re.MULTILINE,
)
WAITS = re.compile(r"wait_|finish_within|asyncio\.timeout|sleep\(| - \w+ < \d")
CLOCKS = {"monotonic", "perf_counter", "time"}
SHORT = 10
# Where the short time is the subject. "file::function" each.
ALLOWED = {
    "short limit": {
        "integration/sessions/test_unwritable_session.py::_is_refused",
        "unit/test_llm_seam.py::test_the_event_loop_is_blocked_too",
    },
    "seconds compared": {
        "unit/browser/driver/test_driver.py::"
        "test_boxes_coordinates_moves_dialog_chain_popups_and_navigation",
        "unit/browser/driver/test_driver.py::test_settle_returns_on_an_animated_page",
        "unit/laboratory/connection/away/test_known_after_restart.py::"
        "test_a_session_is_there_again_with_its_machine",
        "unit/machines/test_worker_session.py::"
        "test_the_next_start_sends_what_the_shutdown_could_not",
        "unit/terminal/launch/test_ktui.py::"
        "test_leaving_does_not_wait_for_the_input",
        "unit/terrarium/recipe/test_inputs.py::"
        "test_a_declared_input_reaches_its_creature",
        "unit/utils/gitview/test_hostile.py::"
        "test_a_repository_cannot_send_us_to_another_machine",
        "unit/utils/test_logging.py::test_a_log_that_has_ended_is_not_waited_for",
    },
    # Here the pause shows that something stays.
    "pause for an event": {
        "integration/server/test_auth_workflows.py::"
        "test_running_agents_survive_idle_time_and_capacity_pressure",
        "integration/terminal/test_ktui.py::"
        "test_chat_queue_approval_commands_and_exit",
        "integration/terminal/test_ktui_lessons.py::_graph",
        "unit/computer/linux/hand/test_hand.py::"
        "test_a_script_without_an_end_is_ended_and_its_programs_stay",
        "unit/laboratory/connection/away/test_return.py::"
        "test_a_worker_takes_over_its_own_dead_connection",
    },
}


def _name(node: ast.AST) -> str:
    return node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", "")


def _calls(node: ast.AST | None, *names: str) -> bool:
    return isinstance(node, ast.Call) and _name(node.func) in names


def _number(node: ast.AST | None) -> float | None:
    value = node.value if isinstance(node, ast.Constant) else None
    return value if type(value) in (int, float) else None


def _limit(node: ast.AST) -> float | None:
    """The seconds a call waits for something, when they are written in it."""
    if not isinstance(node, ast.Call):
        return None
    named = {word.arg: word.value for word in node.keywords}
    match _name(node.func):
        case "wait_until" | "wait_until_sync" | "wait_for":
            place = 1
        case "finish_within":
            place = 2
        case "timeout" if _name(getattr(node.func, "value", node)) == "asyncio":
            place = 0
        case _:
            return None
    at = node.args[place] if len(node.args) > place else None
    return _number(named.get("timeout", at))


def _meant_to_end(tree: ast.AST) -> set[int]:
    """What stands where the end of the time is expected."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.With | ast.AsyncWith):
            calls = [one.context_expr for one in node.items]
            ends = [a for c in calls if _calls(c, "raises", "suppress") for a in c.args]
        elif isinstance(node, ast.Try):
            ends = [one.type for one in node.handlers if one.type]
        else:
            continue
        if any("Timeout" in ast.unparse(one) for one in ends):
            found |= {id(part) for one in node.body for part in ast.walk(one)}
    return found


def _is_seconds_compared(node: ast.AST) -> bool:
    if not isinstance(node, ast.Compare) or not isinstance(node.ops[0], ast.Lt):
        return False
    most = _number(node.comparators[0])
    past = isinstance(node.left, ast.BinOp) and isinstance(node.left.op, ast.Sub)
    return (
        past and _calls(node.left.left, *CLOCKS) and most is not None and most < SHORT
    )


def _pauses(node: ast.AST) -> Iterator[ast.stmt]:
    """Each ``assert`` that something is there, right after a sleep."""
    for field in ("body", "orelse", "finalbody"):
        lines = getattr(node, field, None)
        lines = lines if isinstance(lines, list) else []
        for pause, then in zip(lines, lines[1:]):
            call = getattr(pause, "value", None)
            call = call.value if isinstance(call, ast.Await) else call
            if not _calls(call, "sleep") or not isinstance(then, ast.Assert):
                continue
            if not call.args or not _number(call.args[0]):
                continue
            test = then.test
            ops = test.ops if isinstance(test, ast.Compare) else [None]
            if _calls(test, "any") or isinstance(ops[0], ast.In | ast.Gt | ast.GtE):
                yield then


def found_in(source: str) -> set[tuple[str, str, int]]:
    """(what is wrong, function, line) for all that counts on a fast computer."""
    tree, found, fine = ast.parse(source), set(), None
    for node in ast.walk(tree):
        seconds = _limit(node)
        if seconds is not None and 1 <= seconds < SHORT:
            fine = _meant_to_end(tree) if fine is None else fine
            if id(node) not in fine:
                found.add(("short limit", node.lineno))
        if _is_seconds_compared(node):
            found.add(("seconds compared", node.lineno))
        found |= {("pause for an event", line.lineno) for line in _pauses(node)}
    return {(what, _function_at(tree, line), line) for what, line in found}


def _function_at(tree: ast.AST, line: int) -> str:
    """The name of the innermost function with that line."""
    kinds = ast.FunctionDef | ast.AsyncFunctionDef
    around = [n for n in ast.walk(tree) if isinstance(n, kinds)]
    around = [one for one in around if one.lineno <= line <= one.end_lineno]
    return max(around, key=lambda one: one.lineno).name if around else ""


def test_no_test_counts_on_a_fast_computer():
    wrong, met = [], set()
    for path in sorted(TESTS.rglob("*.py")):
        name = path.relative_to(TESTS).as_posix()
        if name.startswith(("manual/", "fixtures/")) or path == Path(__file__):
            continue
        source = path.read_text("utf-8")
        if not MAY_COUNT.search(source) or not WAITS.search(source):
            continue
        for what, function, line in found_in(source):
            place = f"{name}::{function}"
            if place in ALLOWED[what]:
                met.add((what, place))
            else:
                wrong.append(f"{name}:{line}: {what} ({function})")
    assert not wrong, "see tests/README.md, 'On a slow machine':\n" + "\n".join(wrong)
    unused = {(what, one) for what, all_ in ALLOWED.items() for one in all_} - met
    assert not unused, f"allowed and not there any more: {unused}"


@pytest.mark.parametrize(
    ("line", "wrong"),
    [
        ("await wait_until(ready, timeout=5)", "short limit"),
        ("await wait_until(ready)", None),
        ("await asyncio.wait_for(task, 30)", None),
        ("with raises(TimeoutError): await asyncio.wait_for(task, 1)", None),
        ("async with asyncio.timeout(3): await task", "short limit"),
        ("assert time.monotonic() - began < 2", "seconds compared"),
        ("assert time.monotonic() - began < other / 2", None),
        ("await asyncio.sleep(0.1); assert 'a' in heard", "pause for an event"),
        ("time.sleep(1); assert any(heard)", "pause for an event"),
        ("await asyncio.sleep(0.1); assert heard == []", None),
    ],
)
def test_what_counts_as_such(line, wrong):
    found = found_in(f"async def test():\n    {line}\n")
    assert {what for what, _function, _line in found} == ({wrong} if wrong else set())
