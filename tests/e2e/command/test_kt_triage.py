"""E2E journey: KT misbehaves, and ``kt triage`` hands it to a coding agent of the user.

The agents are stand-ins called ``claude``, ``codex`` and ``agy`` that write down how they
were started. Every folder on the way has a name with blanks and signs of a shell.
"""

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from tests.e2e._kt import SOURCE

pytestmark = pytest.mark.timeout(240)

TOKEN = "lab-token-of-this-server"
AGENT = """import json, os, sys
said = {"program": sys.argv[1], "args": sys.argv[2:], "cwd": os.getcwd()}
with open(os.environ["TEST_STARTED"], "w", encoding="utf-8") as file:
    json.dump(said, file)
sys.exit(int(os.environ.get("TEST_ENDS", "0")))
"""
# Read by Python before anything else: a library of KT is gone.
WITHOUT_YAML = "import sys\nsys.modules['yaml'] = None\n"


class Computer:
    """A user's computer with some agents installed."""

    def __init__(self, root: Path, *agents: str) -> None:
        self.home = root / "my kt (new) & old"
        self.started = root / "started.json"
        programs = root / "my programs (x86) & more"
        programs.mkdir()
        script = root / "agent.py"
        script.write_text(AGENT, encoding="utf-8")
        for name in agents:
            if os.name == "nt":
                line = f'@"{sys.executable}" "{script}" {name} %*\r\n'
                (programs / f"{name}.cmd").write_text(line, encoding="utf-8")
            else:
                line = shlex.join([sys.executable, str(script), name])
                (programs / name).write_text(f'#!/bin/sh\nexec {line} "$@"\n')
                (programs / name).chmod(0o755)
        self.env = {
            **os.environ,
            "HOME": str(root),
            "USERPROFILE": str(root),
            "LC_ALL": "en_US.UTF-8",
            "PATH": str(programs),
            "PYTHONPATH": str(SOURCE),
            "TEST_STARTED": str(self.started),
        }
        for name in ("KT_CONFIG_DIR", "KT_SESSION_DIR", "KT_SERVER_RUN_DIR"):
            self.env.pop(name, None)

    def triage(self, *words: str, ends: int = 0) -> str:
        """Run ``kt triage`` without a terminal; what the user reads."""
        done = subprocess.run(
            [sys.executable, "-m", "kohakuterrarium", "triage", *words],
            env=self.env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            timeout=120,
        )
        assert done.returncode == ends, done.stdout + done.stderr
        return done.stdout + done.stderr

    def agent(self) -> dict:
        """How the agent was started, and what lies in its folder."""
        seen = json.loads(self.started.read_text(encoding="utf-8"))
        self.started.unlink()
        folder = Path(seen["cwd"])
        assert folder.parent == self.home / "triage"
        texts = {file.name: file.read_text("utf-8") for file in folder.iterdir()}
        return {**seen, "files": texts}


@pytest.mark.parametrize("name", ["claude", "codex", "agy"])
def test_an_agent_gets_the_facts_and_no_secret(tmp_path, name):
    computer = Computer(tmp_path, name)
    run = computer.home / "run"
    run.mkdir(parents=True)
    state = {"pid": os.getpid(), "url": "http://127.0.0.1:8001", "version": "3.0.0"}
    state["given"] = {"lab_token": TOKEN}
    (run / "web.json").write_text(json.dumps(state), encoding="utf-8")

    computer.triage("--home-dir", str(computer.home), "--model", "some model")

    seen = computer.agent()
    *options, message = seen["args"]
    assert seen["program"] == name
    assert options[:2] == ["--model", "some model"]
    assert options[2:] == (["--prompt-interactive"] if name == "agy" else [])
    (playbook,) = (file for file in seen["files"] if file in message)
    assert "context.md" in seen["files"][playbook]
    facts = seen["files"]["context.md"]
    assert "http://127.0.0.1:8001, version 3.0.0" in facts
    never = facts.partition("## Never read these")[2]
    for place in ("mcp_servers.yaml", "remote-access", "client.yaml", "web.json"):
        assert place in never
    assert TOKEN not in "".join(seen["files"].values())
    # Looking at a fault leaves the folder of KT as it was.
    others = {file.name for file in computer.home.iterdir()} - {"logs", "triage"}
    assert others == {"run"}


def test_the_user_is_told_how_to_go_on(tmp_path):
    computer = Computer(tmp_path, "claude", "codex")
    home = ("--home-dir", str(computer.home))

    said = computer.triage(*home, ends=1)
    assert not computer.started.exists()
    # A command that it names works as it stands there.
    line = next(line for line in said.splitlines() if "--agent codex" in line)
    words = [w.strip('"') for w in shlex.split(line, posix=os.name != "nt")]
    assert words[:2] == ["kt", "triage"]
    computer.env["TEST_ENDS"] = "3"
    said = computer.triage(*words[2:], ends=3)
    seen = computer.agent()
    assert seen["program"] == "codex"
    # The agent failed: another one can be given the same.
    assert seen["cwd"] in said

    said = computer.triage(*home, "--agent", "agy", ends=1)
    assert "agy" in said and "Traceback" not in said
    assert not computer.started.exists()


def test_it_works_when_the_rest_of_kt_does_not(tmp_path):
    computer = Computer(tmp_path, "claude")
    site = tmp_path / "site"
    site.mkdir()
    (site / "sitecustomize.py").write_text(WITHOUT_YAML)
    computer.env["PYTHONPATH"] = os.pathsep.join((str(site), str(SOURCE)))

    computer.triage("--home-dir", str(computer.home))
    assert "yaml" in computer.agent()["files"]["context.md"].partition("## Paths")[0]

    # The config folder cannot be made: a file has its name.
    blocked = tmp_path / "blocked"
    blocked.write_text("")
    said = computer.triage("--home-dir", str(blocked))
    folder = Path(json.loads(computer.started.read_text(encoding="utf-8"))["cwd"])
    assert str(blocked) in (folder / "context.md").read_text(encoding="utf-8"), said
