"""``kt run --task``: one creature, one task, then exit; and a team put together by options."""

import asyncio
import io
import json
import logging
import socket
import sys
import threading
from pathlib import Path

import pytest
import yaml

from kohakuterrarium.bootstrap import agent_init
from kohakuterrarium.cli import main
from kohakuterrarium.cli.run import run
from kohakuterrarium.core.agent.turn import run as turn_run
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.graph.manifest import load_manifest
from kohakuterrarium.terrarium.task import rest
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

LATE = """
import asyncio
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult


class Late(BaseTool):
    tool_name = "late"
    description = "Answers late."
    execution_mode = ExecutionMode["MODE"]
    supports_background = True

    async def _execute(self, args, **_context):
        await asyncio.sleep(float(args.get("seconds", 0)))
        return ToolResult(output="released", exit_code=0)
"""


@pytest.fixture
def creature(tmp_path):
    def write(name="worker", **config):
        folder = tmp_path / name
        folder.mkdir()
        config = {
            "name": name,
            "system_prompt": f"You are {name}.",
            "llm_profile": "codex/gpt-6-astra",
            "input": {"type": "none"},
            "output": {"type": "none"},
            **config,
        }
        (folder / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
        return folder

    return write


@pytest.fixture
def kt(monkeypatch, capsys):
    def ran(*words) -> tuple[int, str, str]:
        words = ["kt", "run", *map(str, words), "--log-stderr", "off"]
        monkeypatch.setattr("sys.argv", words)
        code = main()
        said = capsys.readouterr()
        return code, said.out, said.err

    return ran


@pytest.fixture
def model(monkeypatch):
    def use(llm):
        monkeypatch.setattr(agent_init, "create_llm_provider", lambda *_args: llm)

    return use


@pytest.mark.parametrize(
    "io_config",
    [
        {},
        {"input": {"type": "cli"}},
        {"output": {"type": "stdout"}},
    ],
)
def test_the_answer_is_all_there_is_on_the_output(
    creature, kt, monkeypatch, tmp_path, io_config
):
    monkeypatch.setattr("sys.stdin", io.StringIO("typed by nobody\n"))
    folder, session = creature(**io_config), tmp_path / "task.kohakutr"
    assert kt(folder, "--no-session", "--task", "say hi") == (0, "OK\n", "")
    code, out, err = kt(folder, "--session", session, "--task", "say hi")
    assert (code, out) == (0, "OK\n")
    assert "saved. To resume:" in err and session.exists()


def test_a_task_runs_though_its_web_search_has_no_key(creature, kt, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    search = {"name": "web_search", "options": {"backend": "deepseek"}}
    code, out, err = kt(creature(tools=[search]), "--no-session", "--task", "say hi")
    assert (code, out) == (0, "OK\n")
    assert "'web_search'" in err and "kt config key set deepseek" in err


def test_a_task_comes_from_a_file_or_the_input_too(
    creature, kt, model, monkeypatch, tmp_path
):
    model(ScriptedLLM([ScriptEntry(w.upper(), match=w) for w in ("filed", "piped")]))
    folder = creature()
    (tmp_path / "task.md").write_text("it is filed\n", encoding="utf-8")
    file = ("--no-session", "--task-file")
    assert kt(folder, *file, tmp_path / "task.md")[1] == "FILED\n"
    monkeypatch.setattr("sys.stdin", io.StringIO("it is piped"))
    assert kt(folder, *file, "-")[1] == "PIPED\n"
    code, out, err = kt(folder, *file, tmp_path / "missing.md")
    assert (code, out) == (2, "") and "missing.md" in err


@pytest.mark.parametrize("words", ["", " "])
def test_a_file_beside_empty_words_is_no_command(
    creature, kt, model, monkeypatch, words
):
    model(ScriptedLLM([ScriptEntry("READ", match="/clear")]))
    monkeypatch.setattr("sys.stdin", io.StringIO("/clear"))
    options = ("--no-session", "--task", words, "--task-file", "-")
    assert kt(creature(), *options)[:2] == (0, "READ\n")


def test_a_wait_that_is_over_names_its_option(creature, kt, model):
    call = "[/late]\n@@run_in_background=true\n@@seconds=60\n[late/]"
    model(ScriptedLLM([ScriptEntry(f"Started.\n{call}"), ScriptEntry("Waiting.")]))
    tool = {"name": "late", "type": "custom", "module": "./late.py", "class": "Late"}
    folder = creature(tool_format="bracket", tools=[tool])
    (folder / "late.py").write_text(
        LATE.replace("MODE", "BACKGROUND"), encoding="utf-8"
    )
    options = ("--no-session", "--task", "go", "--task-background-wait", "0.2")
    code, _out, err = kt(folder, *options)
    assert code == 124 and "--task-background-wait" in err.splitlines()[-1]


def test_the_sum_of_a_task_holds_what_its_sub_agents_used(
    creature, kt, model, monkeypatch, capsys, tmp_path
):
    """Fault: a script that adds up what its runs cost pays more than it knows of."""

    def spent(prompt, completion, dollars):
        counts = {"prompt_tokens": prompt, "completion_tokens": completion}
        return counts | {"cached_tokens": prompt // 2, "cost_usd": dollars}

    def told(prompt, completion, dollars):
        both = {"prompt": prompt, "completion": completion, "cached": prompt // 2}
        return both | {"total": prompt + completion, "cost_usd": dollars}

    look = "[/scout]\nlook around\n[scout/]"
    script = [
        ScriptEntry(look, match="what is here", usage=spent(100, 10, 0.25)),
        ScriptEntry("[/tree]\n[tree/]", match="look around", usage=spent(1000, 40, 1)),
        ScriptEntry("A jar.", match="tree", usage=spent(2000, 60, 2)),
        ScriptEntry("One jar.", match="A jar.", usage=spent(200, 20, 0.5)),
        ScriptEntry("Yes.", match="sure", usage=spent(300, 30, 0.75)),
    ]
    model(ScriptedLLM(script))
    scout = {"name": "scout", "description": "Looks.", "tools": ["tree"]}
    folder = creature(
        tool_format="bracket", tools=["tree"], subagents=[{**scout, "type": "custom"}]
    )
    session = tmp_path / "jars.kohakutr"
    options = ("--session", session, "--json", "--task-foreground", "--task")
    code, out, _err = kt(folder, *options, "what is here?")
    report = json.loads(out)
    assert (code, report["answer"]) == (0, "One jar.")
    assert report["tokens"] == told(300, 30, 0.75)
    assert report["all_tokens"] == told(3300, 130, 3.75)
    # The next task in the session has a sum of its own.
    words = ["kt", "resume", str(session), "--json", "--task", "Are you sure?"]
    monkeypatch.setattr("sys.argv", words)
    assert main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report["tokens"] == report["all_tokens"] == told(300, 30, 0.75)


@pytest.mark.parametrize("limit", ["inf", "1e9", "1e300"])
def test_a_task_without_an_end_in_sight_is_done_without_a_fault(
    creature, kt, monkeypatch, limit
):
    """Fault: what watches over the time limit dies of a time no timer can wait."""
    died = []
    monkeypatch.setattr(threading, "excepthook", died.append)
    words = ("--no-session", "--task", "say hi", "--task-timeout", limit)
    assert kt(creature(), *words) == (0, "OK\n", "")
    assert died == []


def test_a_task_in_the_encoding_of_the_system_arrives_whole(
    creature, kt, model, monkeypatch, tmp_path
):
    # A script on Windows writes and pipes its text like this.
    monkeypatch.setattr("locale.getencoding", lambda: "cp950")
    read = ScriptEntry("READ", match="整理這份")
    model(ScriptedLLM([read, read, ScriptEntry("LOST"), ScriptEntry("LOST")]))
    folder, task = creature(), "整理這份筆記".encode("cp950")
    (tmp_path / "task.txt").write_bytes(task)
    file = ("--no-session", "--task-file")
    assert kt(folder, *file, tmp_path / "task.txt")[1] == "READ\n"
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(task), "cp1252"))
    assert kt(folder, *file, "-")[1] == "READ\n"


def test_what_a_config_says_in_vain_is_told_beside_the_answer(creature, kt):
    folder = creature(system_prompt_file="gone.md", tols=[])
    code, out, err = kt(folder, "--no-session", "--task", "say hi")
    assert (code, out) == (0, "OK\n")
    assert "gone.md" in err and "`tools`" in err


@pytest.mark.parametrize(
    ("options", "seconds", "answers", "waited"),
    [
        ((), 0.05, "Started.\nIt is released.", "Waiting for background work"),
        (("--task-background-wait", "60"), 0.05, "It is released.", "up to 60 s"),
        (("--task-background-wait", "0"), 60, "Started.", ""),
        (("--task-foreground",), 0.05, "It is released.", ""),
    ],
)
@pytest.mark.parametrize("mode", ["DIRECT", "BACKGROUND"])
def test_a_task_lasts_as_long_as_its_background_work_may(
    creature, kt, model, mode, options, seconds, answers, waited
):
    call = f"[/late]\n@@run_in_background=true\n@@seconds={seconds}\n[late/]"
    model(
        ScriptedLLM(
            [
                ScriptEntry(f"Started.\n{call}", match="go"),
                ScriptEntry("It is released.", match="released"),
                ScriptEntry("Waiting."),
            ]
        )
    )
    tool = {"name": "late", "type": "custom", "module": "./late.py", "class": "Late"}
    folder = creature(tool_format="bracket", tools=[tool])
    (folder / "late.py").write_text(LATE.replace("MODE", mode), encoding="utf-8")
    code, out, err = kt(folder, "--no-session", "--task", "go", *options)
    assert code == 0 and answers.splitlines()[-1] in out
    assert ("released" in out) is ("released" in answers)
    assert waited in err and ("late" in err) is bool(waited)


class _Model(ScriptedLLM):
    """Says something, then fails or never ends."""

    def __init__(self, end):
        super().__init__([])
        self.end = end

    async def chat(self, *_args, **_kwargs):
        yield "partial"
        await self.end()


async def _refuse():
    raise RuntimeError("401: wrong key")


async def _last_forever():
    await asyncio.Event().wait()


@pytest.mark.parametrize(
    ("end", "limit", "code", "status", "reason"),
    [
        (_refuse, "60", 1, "error", "wrong key"),
        (_last_forever, "0.3", 124, "timeout", ""),
    ],
)
def test_a_failed_task_has_its_exit_code_and_its_session_ends_well(
    creature, kt, model, tmp_path, caplog, end, limit, code, status, reason
):
    model(_Model(end))
    session = tmp_path / "task.kohakutr"
    root = logging.getLogger("kohakuterrarium")
    root.addHandler(caplog.handler)
    try:
        words = ("--session", session, "--task", "hi", "--task-timeout", limit)
        words += ("--json",)
        ended, out, err = kt(creature(), *words)
    finally:
        root.removeHandler(caplog.handler)
    assert ended == code and "Error: " in err and reason in err
    told = json.loads(out)
    assert (told["exit_code"], told["status"]) == (code, status)
    assert told["error"] in err and told["session"] == str(session)
    assert "outage" not in err
    # Nothing is written to the store any more once it is closed.
    closed = [r for r in caplog.records if "closed" in f"{r.getMessage()}{r.__dict__}"]
    assert [r for r in closed if r.levelno >= logging.WARNING] == []
    store = SessionStore(session)
    try:
        assert store.load_meta()["status"] == "paused"
    finally:
        store.close()


@pytest.mark.parametrize(
    ("options", "said"),
    [
        (("--task", "  \n"), "--task needs a non-empty task"),
        (("--task", "go", "--mode", "cli"), "drop --mode cli"),
        (("--task", "go", "--mode", "tui"), "drop --mode tui"),
        (("--task-foreground",), "--task-foreground needs --task"),
        (("--json",), "--json needs --task"),
    ],
)
def test_options_that_contradict_each_other_start_nothing(
    creature, kt, monkeypatch, options, said
):
    monkeypatch.setattr(run, "_run", lambda *_a, **_k: pytest.fail("started"))
    code, out, err = kt(creature(), *options)
    assert (code, out) == (2, "") and said in err


@pytest.mark.parametrize(
    ("stop", "task", "code", "stream", "words"),
    [
        (RuntimeError("no model"), True, 1, 2, "Error: no model"),
        (RuntimeError("no model"), False, 1, 2, "Error: no model"),
        (KeyboardInterrupt(), True, 130, 2, "Interrupted"),
        (KeyboardInterrupt(), False, 0, 1, "Interrupted"),
    ],
)
def test_a_script_reads_only_answers_when_a_run_ends_early(
    creature, kt, monkeypatch, stop, task, code, stream, words
):
    async def end(*_args, **_kwargs):
        raise stop

    monkeypatch.setattr(run, "_run", end)
    said = kt(creature(), *(["--task", "go"] if task else []))
    assert said[0] == code and words in said[stream] and said[3 - stream] == ""


def test_creatures_and_channels_are_added_by_options(
    creature, kt, monkeypatch, tmp_path
):
    """Whoever is added is on the channel, and leaves the keyboard to the first."""
    monkeypatch.setattr("sys.stdin", typed := io.StringIO("typed by nobody\n"))
    session = tmp_path / "team.kohakutr"
    helper = creature("helper", input={"type": "cli"})
    more = ("--add", helper, "--channel", "reviews", "--session", session)
    assert kt(creature(), *more, "--task", "hi")[:2] == (0, "OK\n")
    assert typed.read() == "typed by nobody\n"
    # One that cannot be added is told, and not among the answers.
    code, out, err = kt(creature("other"), "--add", tmp_path / "x", "--task", "hi")
    assert (code, out) == (0, "OK\n") and "--add" in err
    store = SessionStore(session)
    try:
        manifest = load_manifest(store)
    finally:
        store.close()
    # Put together here, they stay together when a line between them is taken off.
    [held] = {one.member_group for one in manifest.creatures}
    assert held
    assert [member.name for member in manifest.creatures] == ["worker", "helper"]
    for edges in (manifest.listen, manifest.send):
        assert {(who.split("_")[0], channel) for who, channel in edges} == {
            ("worker", "reviews"),
            ("helper", "reviews"),
        }


SERVER = """
import http.server
import socketserver
from pathlib import Path
server = socketserver.TCPServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)
Path(__file__).with_name("port").write_text(str(server.server_address[1]))
print("Serving", flush=True)
server.serve_forever()
"""
BUILD = "import time; time.sleep(2); print('built', flush=True)"


@pytest.mark.parametrize("beside", [False, True])
def test_a_server_left_running_is_ended_with_the_run(
    creature, kt, model, monkeypatch, beside
):
    monkeypatch.setattr(rest, "QUIET_SECONDS", 0.3)
    monkeypatch.setattr(turn_run, "_ASK_EVERY_S", 0.1)
    folder = creature(tool_format="bracket", tools=["bash"])
    calls = ""
    for name, code in (("server", SERVER), ("build", BUILD))[: 1 + beside]:
        (folder / f"{name}.py").write_text(code, encoding="utf-8")
        script = (folder / f"{name}.py").as_posix()
        command = f"'{Path(sys.executable).as_posix()}' '{script}'"
        calls += f"\n[/bash]\n@@run_in_background=true\n{command}\n[bash/]"
    replies = [
        ScriptEntry(f"Starting.{calls}", match="go"),
        ScriptEntry("It is built and serves.", match="built"),
        ScriptEntry("It is started."),
    ]
    model(ScriptedLLM(replies))
    code, out, err = kt(folder, "--no-session", "--task", "go")
    assert code == 0
    assert out.rstrip().endswith("built and serves." if beside else "started.")
    assert "only waiting for requests: bash" in err
    assert "--task-background-wait inf" in err
    port = int((folder / "port").read_text())
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), timeout=5).close()
