"""``kt mcp-serve start`` when the public address of the setup leads nowhere."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.helpers.fake_codex_issuer import free_port

SRC = Path(__file__).resolve().parents[2] / "src"
RUNS_HERE = "runs on this computer"
# The longest a start waits when nothing is known about the address.
LONGEST_WAIT_S = 30


@pytest.mark.timeout(300)
def test_a_start_ends_soon_and_the_server_stays(tmp_path):
    """an address nobody answers at: the start says so and ends → it runs → a tunnel
    program that ends at once: the same, with what is wrong."""
    home, project = tmp_path / "home", tmp_path / "project"
    project.mkdir()
    env = {**os.environ, "PYTHONPATH": str(SRC), "PYTHONUTF8": "1"}
    env["KT_CONFIG_DIR"] = str(home)

    def cli(*command):
        done = subprocess.run(
            [sys.executable, "-m", "kohakuterrarium", "mcp-serve", *map(str, command)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            cwd=project,
            timeout=100,
        )
        return done.returncode, done.stdout + done.stderr

    def set_up(*settings):
        code, said = cli("setup", "--non-interactive", *settings)
        assert code == 0, said

    def starts_without_address(command):
        began = time.monotonic()
        code, said = cli(command)
        assert code == 1 and RUNS_HERE in said, said
        assert time.monotonic() - began < LONGEST_WAIT_S
        now = json.loads(cli("status", "--json")[1])
        assert now["running"] and now["local_ready"] and not now["public_ready"]
        return said

    address = ("--origin", "https://kt-mcp-test.invalid", "--port", free_port())
    try:
        set_up("--mode", "external", *address)
        starts_without_address("start")
        # Python is no ngrok: it ends at once with an error.
        set_up("--mode", "ngrok", "--ngrok-bin", sys.executable)
        assert "exited" in starts_without_address("restart")
    finally:
        cli("stop")
