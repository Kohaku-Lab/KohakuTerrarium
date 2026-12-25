"""``kt run`` and ``kt resume`` without a terminal: lines in, answers out, an exit code."""

import io
import re

import pytest
import yaml

from kohakuterrarium.bootstrap import agent_init
from kohakuterrarium.cli.resume import resume
from kohakuterrarium.cli.run import run
from kohakuterrarium.core.agent.turn.run import AgentTurnMixin
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

pytestmark = pytest.mark.usefixtures("hurried")
TIMER = [{"type": "timer", "options": {"interval": 3600}, "prompt": "tick"}]
LATE_TOOL = """
import asyncio
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult


class Late(BaseTool):
    tool_name = "late"
    description = "Answers late."
    execution_mode = ExecutionMode.BACKGROUND
    supports_background = True

    async def _execute(self, args, **_context):
        await asyncio.sleep(0.2)
        return ToolResult(output="released", exit_code=0)
"""


class _Model(ScriptedLLM):
    """Answers a line with itself in capitals; ``bad`` lines have no model."""

    async def chat(self, messages, **kwargs):
        said = self._normalize_messages(messages)[-1]["content"]
        # A whole word: the id of a job may have the letters in it.
        if re.search(r"\bbad\b", str(said)):
            raise RuntimeError("401: wrong key")
        async for chunk in super().chat(messages, **kwargs):
            yield chunk


@pytest.fixture
def model(monkeypatch):
    script = [ScriptEntry(word.upper(), match=word) for word in ("one", "two", "three")]
    llm = _Model(script)
    monkeypatch.setattr(agent_init, "create_llm_provider", lambda *_args: llm)
    return llm


@pytest.fixture
def lines(monkeypatch):
    return lambda text: monkeypatch.setattr("sys.stdin", io.StringIO(text))


def _creature(root, name="solo", **extra):
    folder = root / name
    folder.mkdir()
    config = {
        "name": name,
        "system_prompt": f"You are {name}.",
        "llm_profile": "codex/gpt-6-astra",
        "output": {"type": "stdout"},
        **extra,
    }
    (folder / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    return str(folder)


async def _run(path, *, session=None):
    return await run._run(
        path,
        session=session,
        llm=None,
        io_mode=None,
        extra_creatures=[],
        extra_channels=[],
    )


async def test_each_line_is_answered_and_the_end_of_the_lines_ends_the_run(
    tmp_path, model, lines, capsys
):
    lines("one\n\n\ntwo")
    session = str(tmp_path / "s.kohakutr")
    assert await _run(_creature(tmp_path), session=session) == 0
    out = capsys.readouterr()
    assert out.out == "ONE\nTWO\n"
    assert "saved. To resume:" in out.err

    lines("three\n")
    code = await resume._run(session, None, None, None)
    assert (code, capsys.readouterr().out) == (0, "THREE\n")
    assert "one" in str(model.call_log[-1]) and "TWO" in str(model.call_log[-1])


async def test_a_failed_turn_is_named_and_makes_the_exit_code(
    tmp_path, model, lines, capsys
):
    lines("bad\none\n")
    assert await _run(_creature(tmp_path)) == 1
    out = capsys.readouterr()
    assert out.out.strip() == "ONE"
    assert "Error: " in out.err and "401: wrong key" in out.err


async def test_input_that_cannot_be_read_is_a_failure(
    tmp_path, model, monkeypatch, capsys
):
    text = io.TextIOWrapper(io.BytesIO(b"\xff\xfe\n"), encoding="utf-8")
    monkeypatch.setattr("sys.stdin", text)
    assert await _run(_creature(tmp_path)) == 1
    assert "The input cannot be read" in capsys.readouterr().err


async def test_an_empty_input_is_told(tmp_path, model, lines, capsys):
    lines("\n")
    assert await _run(_creature(tmp_path)) == 0
    out = capsys.readouterr()
    assert out.out == "" and "--task" in out.err


async def test_a_background_job_reports_back_before_the_run_ends(
    tmp_path, model, lines, capsys
):
    model.script = [
        ScriptEntry("Started.\n[/late]\n@@run_in_background=true\n[late/]", match="go"),
        ScriptEntry("It is released."),
    ]
    tool = {"name": "late", "type": "custom", "module": "./late.py", "class": "Late"}
    path = _creature(tmp_path, tool_format="bracket", tools=[tool])
    (tmp_path / "solo" / "late.py").write_text(LATE_TOOL, encoding="utf-8")
    lines("go\n")
    assert await _run(path) == 0
    out = capsys.readouterr()
    assert "It is released." in out.out
    assert "Waiting for background work: late" in out.err


async def test_a_question_does_not_wait_for_a_person_who_is_not_there(
    tmp_path, model, lines, capsys
):
    model.script = [
        ScriptEntry("[/ask_user]\n@@question=Which one?\n[ask_user/]", match="go"),
        ScriptEntry("Then the first."),
    ]
    tool = {"name": "ask_user", "type": "builtin"}
    lines("go\n")
    assert await _run(_creature(tmp_path, tool_format="bracket", tools=[tool])) == 0
    assert capsys.readouterr().out == "Then the first.\n"
    assert "no responder" in str(model.call_log[-1])


async def test_a_timer_goes_on_after_the_lines_until_exit_is_among_them(
    tmp_path, model, lines, capsys, goes_on
):
    path = _creature(tmp_path, triggers=TIMER)
    lines("one\n")
    assert await goes_on(_run(path), lambda: len(model.call_log) == 1)
    lines("two\n/exit\nthree\n")
    assert await _run(path) == 0
    assert capsys.readouterr().out == "ONE\nTWO\n"


@pytest.mark.parametrize("kind", ["tui", "cli_nonblocking"])
async def test_another_terminal_input_gives_way_to_the_lines(
    tmp_path, model, lines, capsys, kind
):
    output = "tui" if kind == "tui" else "stdout"
    path = _creature(tmp_path, input={"type": kind}, output={"type": output})
    lines("one\n")
    assert await _run(path) == 0
    assert capsys.readouterr().out == "ONE\n"


async def test_the_root_of_a_team_reads_the_lines_and_the_team_finishes(
    tmp_path, model, lines, capsys, monkeypatch
):
    waited = []
    original = AgentTurnMixin.wait_until_settled

    async def recording(agent, **kwargs):
        waited.append(agent.config.name)
        await original(agent, **kwargs)

    monkeypatch.setattr(AgentTurnMixin, "wait_until_settled", recording)
    members = [
        {
            "name": name,
            "system_prompt": f"You are {name}.",
            "output": {"type": "stdout"},
        }
        for name in ("root", "worker")
    ]
    team = tmp_path / "team"
    team.mkdir()
    recipe = {"name": "team", "root": members[0], "creatures": members[1:]}
    (team / "terrarium.yaml").write_text(yaml.safe_dump({"terrarium": recipe}))
    lines("one\n")
    assert await _run(str(team)) == 0
    out = capsys.readouterr()
    assert out.out == "ONE\n" and "talking to" not in out.err
    assert set(waited) == {"root", "worker"}
