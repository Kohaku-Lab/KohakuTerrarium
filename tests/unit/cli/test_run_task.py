"""``kt run --task``: one creature, one turn, then exit."""

import io
import logging

import pytest
import yaml

from kohakuterrarium.bootstrap import agent_init
from kohakuterrarium.cli import _main as cli_main
from kohakuterrarium.cli import run
from kohakuterrarium.core.turn import TurnResult
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM


def _creature_dir(root, name="worker", input_type="none", output_type="none"):
    folder = root / name
    folder.mkdir()
    (folder / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "name": name,
                "system_prompt": f"You are {name}.",
                "llm_profile": "codex/gpt-6-astra",
                "input": {"type": input_type},
                "output": {"type": output_type},
                "include_tools_in_prompt": False,
                "include_hints_in_prompt": False,
            }
        ),
        encoding="utf-8",
    )
    return folder


class _Agent:
    def __init__(self, result):
        self.result = result
        self.calls = []

    async def run(self, content, **kwargs):
        self.calls.append(("run", content, kwargs))
        return self.result

    async def run_until_settled(self, content, **kwargs):
        self.calls.append(("run_until_settled", content, kwargs))
        return self.result


class _RefusingLLM(ScriptedLLM):
    async def chat(self, *_args, **_kwargs):
        raise RuntimeError("401: wrong key")
        yield ""


class TestRunTask:
    def test_the_reply_is_the_only_thing_on_stdout(self, tmp_path, capsys):
        folder = _creature_dir(tmp_path)
        code = run.run_agent_cli(
            str(folder), "ERROR", session=None, task="say hi", log_stderr="off"
        )
        out = capsys.readouterr()
        assert code == 0
        assert out.out == "OK\n"

    def test_a_terminal_input_is_left_unmounted(self, tmp_path, capsys, monkeypatch):
        monkeypatch.setattr("sys.stdin", io.StringIO("typed by nobody\n"))
        folder = _creature_dir(tmp_path, input_type="cli")
        code = run.run_agent_cli(
            str(folder), "ERROR", session=None, task="say hi", log_stderr="off"
        )
        assert code == 0
        assert capsys.readouterr().out == "OK\n"

    def test_a_creature_that_prints_its_output_says_the_reply_once(
        self, tmp_path, capsys
    ):
        folder = _creature_dir(tmp_path, output_type="stdout")
        code = run.run_agent_cli(
            str(folder), "ERROR", session=None, task="say hi", log_stderr="off"
        )
        assert code == 0
        assert capsys.readouterr().out == "OK\n"

    def test_a_saved_session_is_announced_on_stderr(self, tmp_path, capsys):
        folder = _creature_dir(tmp_path)
        session = tmp_path / "task.kohakutr"
        code = run.run_agent_cli(
            str(folder), "ERROR", session=str(session), task="hi", log_stderr="off"
        )
        out = capsys.readouterr()
        assert code == 0
        assert out.out == "OK\n"
        assert "Session saved" in out.err
        assert session.exists()

    @pytest.mark.parametrize(
        ("background_wait", "idle_timeout", "limit"),
        [(600.0, 600.0, " for up to 600 s"), (float("inf"), None, "")],
    )
    async def test_the_task_runs_until_its_background_work_is_done(
        self, capsys, monkeypatch, background_wait, idle_timeout, limit
    ):
        agent = _Agent(TurnResult(status="ok", text="done"))
        assert await run._run_task(agent, "do it", 30.0, background_wait) == 0
        ((name, content, options),) = agent.calls
        on_wait = options.pop("on_wait")
        assert (name, content) == ("run_until_settled", "do it")
        assert options == {
            "timeout": 30.0,
            "idle_timeout": idle_timeout,
            "wait_notice_every": 3600.0,
            "source": "task",
            "raise_on_error": False,
        }
        assert capsys.readouterr().out == "done\n"
        on_wait(["bash[ab12cd] (npm run dev)", "explore[99]"])
        out = capsys.readouterr()
        assert out.out == ""
        assert out.err == (
            f"Waiting{limit} for background work (--task-background-wait): "
            "bash[ab12cd] (npm run dev), explore[99]\n"
        )
        now = run.time.monotonic()
        monkeypatch.setattr(run.time, "monotonic", lambda: now + 2 * 3600)
        on_wait(["explore[99]"])
        assert capsys.readouterr().err.startswith(f"After 2 h: waiting{limit} for ")

    def test_the_wait_has_no_limit_unless_one_is_given(self, capsys):
        parser = cli_main._build_parser()

        def wait(*options):
            args = parser.parse_args(["run", "x", "--task", "t", *options])
            return args.task_background_wait

        assert wait() == run.TASK_BACKGROUND_WAIT == float("inf")
        assert wait("--task-background-wait", "0") == 0
        assert wait("--task-background-wait", "90") == 90
        for bad in ("-1", "nan", "soon"):
            with pytest.raises(SystemExit):
                wait(f"--task-background-wait={bad}")
        assert "not 0 or more seconds" in capsys.readouterr().err

    async def test_a_background_wait_of_zero_ends_with_the_first_turn(self, capsys):
        agent = _Agent(TurnResult(status="ok", text="done"))
        assert await run._run_task(agent, "do it", 30.0, 0) == 0
        assert agent.calls == [
            (
                "run",
                "do it",
                {"timeout": 30.0, "source": "task", "raise_on_error": False},
            )
        ]
        assert capsys.readouterr().out == "done\n"

    @pytest.mark.parametrize(
        ("result", "code", "message"),
        [
            (TurnResult(status="error", text="partial", error="boom"), 1, "boom"),
            (TurnResult(status="error"), 1, "error"),
            (TurnResult(status="stopped", error="Stopped: again"), 1, "Stopped: again"),
            (TurnResult(status="timeout", text="partial"), 124, "timeout"),
        ],
    )
    async def test_a_failed_turn_exits_non_zero_and_keeps_what_was_said(
        self, capsys, result, code, message
    ):
        assert await run._run_task(_Agent(result), "do it", None, 60) == code
        out = capsys.readouterr()
        assert out.out == ("partial\n" if result.text else "")
        assert out.err == f"Error: {message}\n"

    def test_task_foreground_turns_background_jobs_off_for_the_creature(
        self, tmp_path, capsys, monkeypatch
    ):
        built = []
        original = Terrarium.add_creature

        async def recording(self, config, **kwargs):
            built.append(config)
            return await original(self, config, **kwargs)

        monkeypatch.setattr(Terrarium, "add_creature", recording)
        folder = str(_creature_dir(tmp_path))
        for foreground in (True, False):
            code = run.run_agent_cli(
                folder,
                "ERROR",
                session=None,
                task="say hi",
                log_stderr="off",
                task_foreground=foreground,
            )
            assert code == 0
            assert capsys.readouterr().out == "OK\n"
        assert built[0].background_jobs is False
        assert built[1] == folder

    def test_task_foreground_without_a_task_is_refused(self, tmp_path, capsys):
        folder = str(_creature_dir(tmp_path))
        assert run.run_agent_cli(folder, "ERROR", task_foreground=True) == 2
        assert "--task-foreground needs --task" in capsys.readouterr().err

    @pytest.mark.parametrize(
        ("task", "mode", "recipe", "expected"),
        [
            ("  \n", None, False, "--task needs a non-empty task"),
            ("go", "cli", False, "drop --mode cli"),
            ("go", "tui", False, "drop --mode tui"),
            ("go", None, True, "not a recipe"),
        ],
    )
    def test_arguments_a_task_cannot_run_with_are_refused_before_anything_starts(
        self, tmp_path, capsys, monkeypatch, task, mode, recipe, expected
    ):
        started = []
        monkeypatch.setattr(run, "_looks_like_recipe", lambda path: recipe)
        monkeypatch.setattr(run, "_run", lambda *a, **k: started.append(1))
        code = run.run_agent_cli(
            str(_creature_dir(tmp_path)), "ERROR", io_mode=mode, task=task
        )
        out = capsys.readouterr()
        assert code == 2
        assert expected in out.err
        assert out.out == ""
        assert started == []

    def test_a_run_that_cannot_start_reports_on_stderr(
        self, tmp_path, capsys, monkeypatch
    ):
        async def broken(*args, **kwargs):
            raise RuntimeError("no model")

        monkeypatch.setattr(run, "_run", broken)
        folder = str(_creature_dir(tmp_path))
        assert run.run_agent_cli(folder, "ERROR", task="go", log_stderr="off") == 1
        out = capsys.readouterr()
        assert (out.out, out.err) == ("", "Error: no model\n")
        assert run.run_agent_cli(folder, "ERROR", log_stderr="off") == 1
        assert capsys.readouterr().out == "Error: no model\n"

    def test_an_interrupt_is_exit_130(self, tmp_path, capsys, monkeypatch):
        async def interrupted(*args, **kwargs):
            raise KeyboardInterrupt

        monkeypatch.setattr(run, "_run", interrupted)
        folder = str(_creature_dir(tmp_path))
        assert run.run_agent_cli(folder, "ERROR", task="go", log_stderr="off") == 130
        assert capsys.readouterr().out == ""
        assert run.run_agent_cli(folder, "ERROR", log_stderr="off") == 0


class TestTaskArguments:
    def _parse(self, *argv):
        return cli_main._build_parser().parse_args(["run", "creature", *argv])

    def test_task_text_comes_from_the_flag_a_file_or_stdin(self, tmp_path, monkeypatch):
        assert cli_main._task_input(self._parse()) is None
        assert cli_main._task_input(self._parse("--task", "go")) == "go"
        path = tmp_path / "task.md"
        path.write_text("from a file\n", encoding="utf-8")
        assert cli_main._task_input(self._parse("--task-file", str(path))) == (
            "from a file\n"
        )
        monkeypatch.setattr("sys.stdin", io.StringIO("piped"))
        assert cli_main._task_input(self._parse("--task-file", "-")) == "piped"

    def test_task_and_task_file_exclude_each_other(self, capsys):
        with pytest.raises(SystemExit):
            self._parse("--task", "go", "--task-file", "x")
        capsys.readouterr()

    def test_the_task_and_its_timeout_reach_the_run(self, monkeypatch):
        seen = {}
        monkeypatch.setattr(
            cli_main, "run_agent_cli", lambda *a, **k: seen.update(k) or 0
        )
        monkeypatch.setattr(cli_main, "take_next_session", lambda: None)
        args = self._parse("--task", "go", "--task-timeout", "90", "--no-session")
        assert cli_main._dispatch_run(args) == 0
        assert (seen["task"], seen["task_timeout"]) == ("go", 90.0)
        assert seen["session"] is None
        assert seen["task_background_wait"] == float("inf")
        args = self._parse("--task", "go", "--task-background-wait", "45")
        assert cli_main._dispatch_run(args) == 0
        assert seen["task_background_wait"] == 45.0
        assert seen["task_foreground"] is False
        args = self._parse("--task", "go", "--task-foreground")
        assert cli_main._dispatch_run(args) == 0
        assert seen["task_foreground"] is True

    def test_an_unreadable_task_file_stops_before_the_run(
        self, tmp_path, capsys, monkeypatch
    ):
        monkeypatch.setattr(
            cli_main, "run_agent_cli", lambda *a, **k: pytest.fail("ran")
        )
        args = self._parse("--task-file", str(tmp_path / "missing.md"))
        assert cli_main._dispatch_run(args) == 2
        assert "cannot read the task" in capsys.readouterr().err

    @pytest.mark.parametrize("fails", [False, True])
    def test_the_session_is_finished_before_its_store_closes(
        self, tmp_path, capsys, monkeypatch, caplog, fails
    ):
        if fails:

            monkeypatch.setattr(
                agent_init, "create_llm_provider", lambda *_args: _RefusingLLM()
            )
        session = tmp_path / "task.kohakutr"
        logging.getLogger("kohakuterrarium").addHandler(caplog.handler)
        try:
            code = run.run_agent_cli(
                str(_creature_dir(tmp_path)),
                "INFO",
                session=str(session),
                task="hi",
                log_stderr="off",
            )
        finally:
            logging.getLogger("kohakuterrarium").removeHandler(caplog.handler)
        assert code == int(fails)
        noise = [
            r for r in caplog.records if "closed" in r.getMessage() + str(r.__dict__)
        ]
        warnings = [r.getMessage() for r in noise if r.levelno >= logging.WARNING]
        assert warnings == []
        store = SessionStore(session)
        try:
            assert store.load_meta()["status"] == "paused"
        finally:
            store.close()
