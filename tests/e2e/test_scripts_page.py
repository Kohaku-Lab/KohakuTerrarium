"""E2E journey: the scripts of the page "KT in scripts", run as they are printed.

A developer has a repository, copies the scripts of the page into it and uses them: the
review of a change, the report of the night with what cron gives a program, the loop, the
Makefile, two creatures in a pipe, and the session that goes on the next day. Then the
situations the page speaks of: material that looks like a command, a pipe nobody reads, a
question nobody answers, a team, a home that cannot be written, and a run that is stopped.
The only seam is the model (``KT_TEST_LLM_SCRIPT``).
"""

import json
import os
import shutil
import signal
import subprocess
import sys

import psutil
import pytest

from tests.e2e._kt import Kt
from tests.helpers.pages import ROOT, pieces
from tests.helpers.waiting import wait_until_sync

pytestmark = [
    pytest.mark.timeout(300),
    pytest.mark.skipif(os.name == "nt", reason="scripts of bash, make and cron"),
]

PAGE = ROOT / "docs" / "en" / "guides" / "scripts.md"
SLOW = "import time; time.sleep(299)"
SCRIPT = [
    {"match": "return a - b", "response": "`add` subtracts.\n\nVERDICT: fail"},
    {"match": "return b + a", "response": "Nothing is wrong.\n\nVERDICT: pass"},
    {"match": "Write a report", "response": "Two commits yesterday."},
    {"match": "Translate", "find": r"note (\w+)", "response": "Notiz {found}"},
    {"match": "release note", "response": "Jars close.\nLids too."},
    {"match": "Lids too.", "response": "Jars and lids close."},
    {"match": "The jar is open", "response": "Noted."},
    {"match": "/clear", "response": "I read it."},
    {"match": "Which jar", "response": "", "calls": [["ask", {"title": "Left?"}]]},
    {
        "match": "Count the jars",
        "response": "I asked the helper.",
        "calls": [["send_channel", {"channel": "tasks", "message": "Go and look"}]],
    },
    {
        "match": "Go and look",
        "response": "",
        "calls": [["send_channel", {"channel": "found", "message": "Seven here"}]],
    },
    {"match": "Seven here", "response": "Seven jars."},
    {
        "match": "Build it",
        "response": "",
        "calls": [["bash", {"command": f'"{sys.executable}" -c "{SLOW}"'}]],
    },
    "Yes.",
]
TEAM = """
terrarium:
  name: pair
  channels: {tasks: What to do, found: What was found}
  root:
    base_config: "@kt-biome/creatures/general"
    channels: {listen: [found], can_send: [tasks]}
  creatures:
    - name: helper
      base_config: "@kt-biome/creatures/general"
      channels: {listen: [tasks], can_send: [found]}
"""


@pytest.fixture
def kt(tmp_path):
    """One user whose repository has the scripts of the page."""
    kt = Kt(tmp_path / "home", SCRIPT)
    general = kt.home / "kt" / "packages" / "kt-biome" / "creatures" / "general"
    general.mkdir(parents=True)
    (general / "config.yaml").write_text(
        "name: general\nsystem_prompt: You help.\ntools: [bash, read, ask]\n"
    )
    (general.parents[1] / "kohaku.yaml").write_text(
        "name: kt-biome\nversion: 0.0.1\ncreatures: [{name: general}]\n"
    )
    command = kt.home / ".local" / "bin" / "kt"
    command.parent.mkdir(parents=True)
    command.write_text(f'#!/bin/sh\nexec "{sys.executable}" -m kohakuterrarium "$@"\n')
    command.chmod(0o755)
    kt.env["PATH"] = f"{command.parent}{os.pathsep}{kt.env['PATH']}"

    kt.work = kt.home / "project"
    (kt.work / "notes").mkdir(parents=True)
    for name in ("one", "two", "three", "four", "five", "six"):
        (kt.work / "notes" / f"{name}.md").write_text(f"This is note {name}.\n")
    for piece in pieces(PAGE):
        if piece.file and piece.language in ("bash", "yaml"):
            home = piece.file.startswith("bin/")
            path = (kt.home if home else kt.work) / piece.file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(piece.text)
        elif piece.language == "make":
            (kt.work / "Makefile").write_text(piece.text)
    return kt


def _sh(kt: Kt, *command: str, env: dict | None = None, given: str = ""):
    return subprocess.run(
        command,
        env=kt.env if env is None else env,
        cwd=kt.work,
        input=given,
        capture_output=True,
        encoding="utf-8",
        timeout=120,
    )


def test_the_scripts_of_the_page_do_what_it_says(kt):
    def git(*words: str) -> None:
        who = ("-c", "user.name=dev", "-c", "user.email=dev@example.com")
        done = _sh(kt, "git", *who, *words)
        assert done.returncode == 0, done.stderr

    def ran(*command: str, ends: int = 0, **options):
        done = _sh(kt, *command, **options)
        assert done.returncode == ends, f"{command}\n{done.stdout}\n{done.stderr}"
        return done

    source = kt.work / "add.py"
    source.write_text("def add(a, b): return a + b\n")
    git("init", "-q", "-b", "main")
    git("add", "add.py")
    git("commit", "-qm", "one")
    git("checkout", "-qb", "change")
    review = ("bash", "ci/review.sh", "main")
    assert "Nothing to review" in ran(*review).stdout
    source.write_text("def add(a, b): return a - b\n")
    git("commit", "-qam", "two")
    assert "subtracts" in ran(*review, ends=1).stdout
    source.write_text("def add(a, b): return b + a\n")
    git("commit", "-qam", "three")
    ran(*review)

    # What cron gives a program: hardly a path, no variable of the shell, no terminal.
    kept = ("HOME", "KT_CONFIG_DIR", "KT_TEST_LLM_SCRIPT", "PYTHONPATH")
    cron = {name: kt.env[name] for name in kept} | {"PATH": "/usr/bin:/bin"}
    nightly = ("sh", str(kt.home / "bin" / "nightly.sh"))
    done = ran(*nightly, env=cron)
    [report] = (kt.work / "reports").iterdir()
    assert report.read_text() == "Two commits yesterday.\n"
    assert done.stdout + done.stderr == ""
    (kt.home / "script.json").write_text('{"script": [{"breaks": true}]}')
    assert "Error" in ran(*nightly, env=cron, ends=1).stderr
    assert [*(kt.work / "reports").iterdir()] == [report]
    (kt.home / "script.json").write_text(json.dumps({"script": SCRIPT}))

    german = kt.work / "de"
    whole = {f"{n}.md": f"Notiz {n}\n" for n in "one two three four five six".split()}
    ran("bash", "translate.sh")
    assert {path.name: path.read_text() for path in german.iterdir()} == whole
    shutil.rmtree(german)
    if shutil.which("make"):
        ran("make", "-j", "4")
        assert {path.name: path.read_text() for path in german.iterdir()} == whole

    ran("bash", "release.sh")
    assert (kt.work / "release.md").read_text() == "Jars and lids close.\n"

    assert ran("bash", "diary.sh", "The jar is open.").stdout == "Noted.\n"
    calls = kt.home / "again.json"
    known = {"match": "What did I say", "response": "The jar is open."}
    calls.write_text(json.dumps({"script": [known]}))
    kt.env["KT_TEST_LLM_SCRIPT"] = str(calls)
    assert ran("bash", "diary.sh", "What did I say?").stdout == "The jar is open.\n"
    shown = ran("kt", "history", "search", "diary.kohakutr", "jar").stdout
    assert "round 1" in shown and "round 2" in shown


def test_what_a_script_meets(kt, tmp_path):
    general = "@kt-biome/creatures/general"
    run = ("kt", "run", general)

    # A text from elsewhere is never a command, also behind the words of the script.
    for words in ((), ("--task", "What is this?")):
        done = _sh(
            kt, *run, "--no-session", *words, "--task-file", "-", given="/clear\n"
        )
        assert (done.returncode, done.stdout) == (0, "I read it.\n"), done.stderr
    # A pipe that is not part of the task is told, a list that a loop reads is not.
    done = _sh(kt, *run, "--no-session", "--task", "Hi", given="material\n")
    assert done.stdout == "Yes.\n" and "--task-file -" in done.stderr
    (kt.work / "list").write_text("a\nb\n")
    loop = f'while read -r f; do kt run {general} --no-session --task "$f"; done < list'
    done = _sh(kt, "bash", "-c", loop)
    assert done.stdout == "Yes.\nYes.\n" and "--task-file" not in done.stderr

    # Everything about a task as JSON; the question waits in the session.
    done = _sh(kt, *run, "--json", "--task", "Which jar?")
    told = json.loads(done.stdout)
    assert (told["answer"], told["exit_code"], told["error"]) == ("Yes.", 0, None)
    assert told["questions"] == ["Left?"] and "Left?" in done.stderr
    assert told["tools"] == [{"name": "ask", "error": None}]
    again = _sh(kt, "kt", "resume", told["session"], "--json", "--task", "Hi")
    assert json.loads(again.stdout)["session"] == told["session"], again.stderr

    # A team works until nobody has anything left to do; its root answers.
    team = kt.work / "my-team"
    team.mkdir()
    (team / "terrarium.yaml").write_text(TEAM)
    done = _sh(kt, "kt", "run", "./my-team", "--no-session", "--task", "Count the jars")
    assert (done.returncode, done.stdout) == (0, "Seven jars.\n"), done.stderr

    # Who reads only the beginning is not told of an error.
    long = kt.home / "long.json"
    long.write_text(json.dumps({"script": ["line\n" * 50_000]}))
    pipe = f"set -o pipefail; kt run {general} --no-session --task x | head -n 1"
    done = _sh(kt, "bash", "-c", pipe, env={**kt.env, "KT_TEST_LLM_SCRIPT": str(long)})
    assert (done.returncode, done.stdout) == (0, "line\n")
    assert "Error" not in done.stderr and "Exception" not in done.stderr

    if os.geteuid():
        # A home that cannot be written: said in a sentence; a KT folder in it is enough.
        bare = tmp_path / "bare"
        (bare / "full").mkdir(parents=True)
        shutil.copytree(kt.home / "kt", bare / "full" / ".kohakuterrarium")
        for folder in (bare / "full" / ".kohakuterrarium", bare):
            folder.chmod(0o555)
        env = {k: v for k, v in kt.env.items() if k not in ("KT_CONFIG_DIR", "HOME")}
        task = ("--no-session", "--task", "Hi")
        try:
            done = _sh(kt, *run, *task, env={**env, "HOME": str(bare)})
            assert done.returncode == 1 and "KT_CONFIG_DIR" in done.stderr
            assert "Traceback" not in done.stderr
            done = _sh(kt, *run, *task, env={**env, "HOME": str(bare / "full")})
            assert (done.returncode, done.stdout) == (0, "Yes.\n"), done.stderr
        finally:
            for folder in (bare, bare / "full" / ".kohakuterrarium"):
                folder.chmod(0o755)


@pytest.mark.parametrize("sign", ["SIGINT", "SIGTERM", "SIGHUP"])
def test_a_run_that_is_stopped_ends_what_it_began(kt, sign):
    def building() -> list[psutil.Process]:
        found = []
        for process in psutil.process_iter(["cmdline"]):
            words = process.info["cmdline"] or []
            if SLOW in words[-1:]:
                found.append(process)
        return found

    session = kt.work / "stopped.kohakutr"
    task = ("--session", str(session), "--task", "Build it")
    with subprocess.Popen(
        [sys.executable, "-m", kt.command, "run", "@kt-biome/creatures/general", *task],
        env=kt.env,
        cwd=kt.work,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
    ) as process:
        try:
            wait_until_sync(building, what="the command of the creature", timeout=60)
            process.send_signal(getattr(signal, sign))
            out, err = process.communicate(timeout=30)
        finally:
            process.kill()
            left = building()
            for one in left:
                one.kill()
    assert (process.returncode, out, left) == (128 + getattr(signal, sign), "", []), err
    done = _sh(kt, "kt", "resume", str(session), "--task", "Hi")
    assert (done.returncode, done.stdout) == (0, "Yes.\n"), done.stderr


@pytest.mark.skipif(not shutil.which("pwsh"), reason="needs PowerShell")
def test_the_scripts_of_powershell(kt):
    for piece in pieces(PAGE, "powershell"):
        (kt.work / piece.file).write_text(piece.text)
    done = _sh(kt, "pwsh", "-NoProfile", "-File", "translate.ps1")
    assert done.returncode == 0, done.stderr
    made = sorted(path.read_text().strip() for path in (kt.work / "de").iterdir())
    assert made == sorted(f"Notiz {n}" for n in "one two three four five six".split())
