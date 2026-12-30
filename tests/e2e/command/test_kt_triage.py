"""End-to-end tests for ``kt triage`` with isolated executable agent fixtures."""

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from kohakuterrarium.utils.process.identity import identity
from kohakuterrarium.cli.triage.playbook import TRIAGE_PROMPT_FILE_NAME
from kohakuterrarium.cli.triage.session import SECRET_NAMES
from kohakuterrarium.cli.triage.triage import format_rerun_command

SRC = Path(__file__).resolve().parents[3] / "src"

_RECORDER_SCRIPT = """import json, os, sys
record = os.environ["KT_TRIAGE_TEST_RECORD"]
with open(record, "w", encoding="utf-8") as fh:
    json.dump({"command": sys.argv[1], "args": sys.argv[2:], "cwd": os.getcwd()}, fh)
raise SystemExit(int(os.environ.get("KT_TRIAGE_TEST_EXIT", "0")))
"""


def _make_agent_bin(root: Path, commands: tuple[str, ...]) -> tuple[Path, Path]:
    """Create isolated executable shims on a dedicated PATH directory."""
    bin_dir = root / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    script = root / "record_agent.py"
    script.write_text(_RECORDER_SCRIPT, encoding="utf-8")
    record = root / "launch.json"

    for command in commands:
        if os.name == "nt":
            exe = bin_dir / f"{command}.cmd"
            exe.write_text(
                f'@"{sys.executable}" "{script}" {command} %*\r\n', encoding="utf-8"
            )
        else:
            exe = bin_dir / command
            exe.write_text(
                f"#!/bin/sh\nexec {shlex.quote(sys.executable)} "
                f'{shlex.quote(str(script))} {shlex.quote(command)} "$@"\n',
                encoding="utf-8",
            )
            exe.chmod(0o755)
    return bin_dir, record


def _run_triage(
    root: Path,
    bin_dir: Path,
    record: Path,
    extra_args: list[str],
    *,
    exit_code: int = 0,
) -> subprocess.CompletedProcess[str]:
    """Invoke ``python -m kohakuterrarium triage`` with isolated PATH and home dir."""
    home = root / "home with spaces"
    env = os.environ.copy()
    existing_py = env.get("PYTHONPATH")
    env["PYTHONPATH"] = os.pathsep.join(
        [str(SRC), *([existing_py] if existing_py else [])]
    )
    env["PATH"] = str(bin_dir)
    env["KT_TRIAGE_TEST_RECORD"] = str(record)
    env["KT_TRIAGE_TEST_EXIT"] = str(exit_code)
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "kohakuterrarium",
            "triage",
            "--home-dir",
            str(home),
            *extra_args,
        ],
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=30,
    )


@pytest.mark.parametrize(
    ("commands", "agent", "expected_cmd", "model"),
    [
        (("agy",), None, "agy", None),
        (("agy", "codex"), "codex", "codex", "test-model"),
        (("claude", "codex"), "claude", "claude", None),
    ],
)
def test_launches_agent_with_triage_playbook_and_context(
    tmp_path: Path,
    commands: tuple[str, ...],
    agent: str | None,
    expected_cmd: str,
    model: str | None,
):
    bin_dir, record = _make_agent_bin(tmp_path, commands)
    extra: list[str] = []
    if agent is not None:
        extra.extend(["--agent", agent])
    if model is not None:
        extra.extend(["--model", model])

    done = _run_triage(tmp_path, bin_dir, record, extra)
    assert done.returncode == 0, done.stdout + done.stderr

    launch = json.loads(record.read_text(encoding="utf-8"))
    assert launch["command"] == expected_cmd

    expected_prefix: list[str] = []
    if model is not None:
        expected_prefix.extend(["--model", model])
    if expected_cmd == "agy":
        expected_prefix.append("--prompt-interactive")
    assert launch["args"][:-1] == expected_prefix

    session_dir = Path(launch["cwd"])
    prompt_file = session_dir / TRIAGE_PROMPT_FILE_NAME
    context_file = session_dir / "context.md"
    assert str(prompt_file) in launch["args"][-1]
    assert prompt_file.is_file()
    assert context_file.is_file()
    assert str(context_file) in prompt_file.read_text(encoding="utf-8")


def test_multiple_agents_without_tty_prints_rerun_commands_and_exits_nonzero(
    tmp_path: Path,
):
    bin_dir, record = _make_agent_bin(tmp_path, ("agy", "codex"))
    done = _run_triage(tmp_path, bin_dir, record, ["--model", "test model"])
    combined = done.stdout + done.stderr

    assert done.returncode == 1
    assert not record.exists()
    home = str(tmp_path / "home with spaces")
    assert format_rerun_command("codex", home_dir=home, model="test model") in combined
    assert (
        format_rerun_command("antigravity", home_dir=home, model="test model")
        in combined
    )
    assert "--agent claude" not in combined
    assert TRIAGE_PROMPT_FILE_NAME in combined
    assert "Starting" not in combined


def test_no_installed_agents_writes_files_and_prints_manual_instructions(
    tmp_path: Path,
):
    bin_dir, record = _make_agent_bin(tmp_path, ())
    done = _run_triage(tmp_path, bin_dir, record, [])

    assert done.returncode == 0, done.stdout + done.stderr
    assert not record.exists()
    assert TRIAGE_PROMPT_FILE_NAME in done.stdout
    assert "context.md" in done.stdout
    triage_dirs = list((tmp_path / "home with spaces" / "triage").iterdir())
    assert len(triage_dirs) == 1
    assert (triage_dirs[0] / TRIAGE_PROMPT_FILE_NAME).is_file()
    assert (triage_dirs[0] / "context.md").is_file()


def test_requested_unavailable_agent_exits_nonzero(tmp_path: Path):
    bin_dir, record = _make_agent_bin(tmp_path, ("codex",))
    done = _run_triage(tmp_path, bin_dir, record, ["--agent", "claude"])

    assert done.returncode == 1
    assert not record.exists()
    assert "claude" in (done.stdout + done.stderr)


def test_nonzero_agent_exit_propagates_with_retry_guidance(tmp_path: Path):
    bin_dir, record = _make_agent_bin(tmp_path, ("codex",))
    done = _run_triage(tmp_path, bin_dir, record, [], exit_code=2)

    assert done.returncode == 2
    assert record.is_file()
    assert "Codex exited with code 2." in done.stdout
    assert "CODEX_HOME" in done.stdout
    assert TRIAGE_PROMPT_FILE_NAME in done.stdout


@pytest.mark.parametrize("live", [True, False])
def test_context_records_server_liveness_and_never_read_secrets(
    tmp_path: Path, live: bool
):
    home = tmp_path / "home with spaces"
    run_dir = home / "run"
    run_dir.mkdir(parents=True)
    pid = os.getpid() if live else 99999999
    state = {
        "pid": pid,
        "process": identity(pid) if live else None,
        "url": "http://127.0.0.1:8001",
        "version": "3.0.0",
    }
    (run_dir / "web.json").write_text(json.dumps(state), encoding="utf-8")

    bin_dir, record = _make_agent_bin(tmp_path, ())
    done = _run_triage(tmp_path, bin_dir, record, [])
    assert done.returncode == 0, done.stdout + done.stderr

    (session_dir,) = (home / "triage").iterdir()
    context_text = (session_dir / "context.md").read_text(encoding="utf-8")
    if live:
        assert (
            f"running (pid {pid}, http://127.0.0.1:8001, version 3.0.0)" in context_text
        )
    else:
        assert "not running (state file is stale: pid 99999999 is dead" in context_text
    assert "NEVER read" in context_text
    for secret_name in SECRET_NAMES:
        assert secret_name in context_text
