"""E2E journey: the scripts of the page "KT in scripts", run as they are printed.

A developer has a repository, copies the scripts of the page into it and uses them: the
message of a commit, the review of a change, the report of the night with what cron gives a
program, the loops, the Makefile, two creatures in a pipe, and the session that goes on the
next day; the Python script and those of PowerShell on every system. Then the situations the
page speaks of: no key, no network, a timeout, material that looks like a command, a pipe
nobody reads, a question nobody answers, a team, a home that cannot be written, and a run
that is stopped.
The only seam is the model (``KT_TEST_LLM_SCRIPT``).
"""

import csv
import json
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

import psutil
import pytest

from tests.e2e._kt import Kt
from tests.helpers.pages import ROOT, pieces
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(300)
posix = pytest.mark.skipif(os.name == "nt", reason="scripts of bash, make and cron")

PAGE = ROOT / "docs" / "en" / "guides" / "scripts.md"
SLOW = "import time; time.sleep(299)"
EXAMPLES = ROOT / "examples" / "scripts"
GENERAL = "@kt-biome/creatures/general"
STUCK = """
import asyncio, time
from kohakuterrarium import tool

@tool
async def stuck() -> str:
    "Wait."
    await asyncio.to_thread(time.sleep, 9999)
"""
SCRIPT = [
    {"match": "Write the commit message", "response": "Add a before b"},
    {"match": "return a - b", "response": "`add` subtracts.\n\nVERDICT: fail"},
    {"match": "return b + a", "response": "Nothing is wrong.\n\nVERDICT: pass"},
    {"match": "壞了", "response": "Bug"},
    {"match": "Which word fits", "response": "I like it too."},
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
    windows = os.name == "nt"
    command = kt.home / ".local" / "bin" / ("kt.cmd" if windows else "kt")
    command.parent.mkdir(parents=True)
    start, all_words = ("@", "%*") if windows else ("#!/bin/sh\nexec ", '"$@"')
    command.write_text(f'{start}"{sys.executable}" -m kohakuterrarium {all_words}\n')
    command.chmod(0o755)
    kt.env["PATH"] = f"{command.parent}{os.pathsep}{kt.env['PATH']}"

    kt.work = kt.home / "project"
    (kt.work / "notes").mkdir(parents=True)
    for name in ("one", "two", "three", "four", "five", "six"):
        (kt.work / "notes" / f"{name}.md").write_text(f"This is note {name}.\n")
    for piece in pieces(PAGE):
        if piece.file and piece.language in ("bash", "yaml", "python", "powershell"):
            home = piece.file.startswith("bin/")
            path = (kt.home if home else kt.work) / piece.file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(piece.text, encoding="utf-8")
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


@pytest.mark.parametrize("language", ["en", "zh-TW", "zh-CN"])
def test_the_examples_are_the_scripts_of_the_page(language):
    page = ROOT / "docs" / language / "guides" / "scripts.md"
    scripts = ("bash", "yaml", "python", "powershell")
    told = {one.file: one.text for one in pieces(page, *scripts) if one.file}
    kept = {
        path.relative_to(EXAMPLES).as_posix(): path.read_text("utf-8")
        for path in EXAMPLES.rglob("*")
        if path.is_file() and path.suffix != ".pyc"
    }
    assert set(kept) - set(told) == {"README.md"}
    assert {name: kept.get(name) for name in told} == told
    readme = kept["README.md"]
    assert [name for name in told if ".kt/" not in name and name not in readme] == []


@posix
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
    for who in ("AUTHOR", "COMMITTER"):
        kt.env |= {f"GIT_{who}_NAME": "dev", f"GIT_{who}_EMAIL": "dev@example.com"}
    kt.env["GIT_EDITOR"] = "cat"
    assert "Nothing is staged" in ran("bash", "commit-message.sh", ends=1).stderr
    git("add", "add.py")
    commit = ("bash", "commit-message.sh")
    broken = {**kt.env, **_model(kt, [{"response": "", "breaks": True}])}
    ran(*commit, env=broken, ends=1)
    assert _sh(kt, "git", "log").returncode
    assert "Add a before b" in ran(*commit).stdout
    assert ran("git", "log", "--format=%s").stdout == "Add a before b\n"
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
    kept = ("HOME", "KT_CONFIG_DIR", "KT_TEST_LLM_SCRIPT", "PYTHONPATH", "LC_ALL")
    cron = {name: kt.env[name] for name in kept} | {"PATH": "/usr/bin:/bin"}
    nightly = ("sh", str(kt.home / "bin" / "nightly.sh"))
    done = ran(*nightly, env=cron)
    [report] = (kt.work / "reports").iterdir()
    assert report.read_text() == "Two commits yesterday.\n"
    assert done.stdout + done.stderr == ""
    cron["KT_TEST_LLM_SCRIPT"] = broken["KT_TEST_LLM_SCRIPT"]
    assert "Error" in ran(*nightly, env=cron, ends=1).stderr
    assert [*(kt.work / "reports").iterdir()] == [report]

    german = kt.work / "de"
    whole = {f"{n}.md": f"Notiz {n}\n" for n in "one two three four five six".split()}
    for script in ("translate.sh", "translate-four.sh"):
        ran("bash", script)
        assert {path.name: path.read_text() for path in german.iterdir()} == whole
        if script == "translate.sh":
            # One file fails, the others are made; the next run makes what is missing.
            for name in ("one.md", "six.md"):
                (german / name).unlink()
            fails = [{"match": "note one", "response": "", "breaks": True}, *SCRIPT]
            ran("bash", script, env={**kt.env, **_model(kt, fails)}, ends=1)
            assert {path.name for path in german.iterdir()} == set(whole) - {"one.md"}
            ran("bash", script)
            assert (german / "one.md").read_text() == whole["one.md"]
        shutil.rmtree(german)
    if shutil.which("make"):
        ran("make", "-j", "4")
        assert {path.name: path.read_text() for path in german.iterdir()} == whole

    ran("bash", "release.sh")
    assert (kt.work / "release.md").read_text() == "Jars and lids close.\n"

    assert ran("bash", "diary.sh", "The jar is open.").stdout == "Noted.\n"
    known = {"match": "What did I say", "response": "The jar is open."}
    kt.env |= _model(kt, [known])
    assert ran("bash", "diary.sh", "What did I say?").stdout == "The jar is open.\n"
    shown = ran("kt", "history", "search", "diary.kohakutr", "jar").stdout
    assert "round 1" in shown and "round 2" in shown


@posix
def test_what_a_script_meets(kt, tmp_path):
    run = ("kt", "run", GENERAL)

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
    loop = f'while read -r f; do kt run {GENERAL} --no-session --task "$f"; done < list'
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
    long = {**kt.env, **_model(kt, ["line\n" * 50_000])}
    pipe = f"set -o pipefail; kt run {GENERAL} --no-session --task x | head -n 1"
    done = _sh(kt, "bash", "-c", pipe, env=long)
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


@posix
@pytest.mark.parametrize("sign", ["SIGINT", "SIGTERM", "SIGHUP"])
def test_a_run_that_is_stopped_ends_what_it_began(kt, sign):
    # Those of the other signals run beside it, on the same computer.
    slow = f"{SLOW}  # {sign} {kt.home.parent.name}"
    call = ["bash", {"command": f'"{sys.executable}" -c "{slow}"'}]
    kt.env |= _model(
        kt, [{"match": "Build it", "response": "", "calls": [call]}, "Yes."]
    )

    def building() -> list[psutil.Process]:
        found = []
        for process in psutil.process_iter(["cmdline"]):
            words = process.info["cmdline"] or []
            if slow in words[-1:]:
                found.append(process)
        return found

    session = kt.work / "stopped.kohakutr"
    task = ("--session", str(session), "--task", "Build it")
    with subprocess.Popen(
        [sys.executable, "-m", kt.command, "run", GENERAL, *task],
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


def _model(kt: Kt, script: list) -> dict[str, str]:
    """The environment in which the model says ``script``."""
    path = kt.home / f"model-{len(list(kt.home.glob('model-*')))}.json"
    path.write_text(json.dumps({"script": script}), encoding="utf-8")
    return {"KT_TEST_LLM_SCRIPT": str(path)}


def test_the_python_script_goes_by_the_exit_code(kt):
    rows = ["It is 壞了, again.", "I like\nit"]
    with open(kt.work / "feedback.csv", "w", encoding="utf-8", newline="") as file:
        csv.writer(file).writerows([["text"], *([row] for row in rows)])

    def labels(*, script: list | None = None, ends: int = 0) -> tuple[list, str]:
        model = _model(kt, script) if script else {}
        command = (sys.executable, "label_feedback.py")
        done = _sh(kt, *command, env={**kt.env, **model})
        assert done.returncode == ends and "Traceback" not in done.stderr, done.stderr
        with open(kt.work / "labels.csv", encoding="utf-8", newline="") as file:
            return [tuple(row) for row in csv.reader(file)], done.stderr

    first, said = labels()
    assert first == [("text", "label"), (rows[0], "bug"), (rows[1], "?")]
    assert "USD" in said
    # Each answer comes too late: tried twice, then the next line has its turn.
    script = kt.work / "label_feedback.py"
    script.write_text(script.read_text("utf-8").replace('"60"', '"1"'), "utf-8")
    slow = {"response": "bug " * 200, "delay_per_chunk": 1, "chunk_size": 4}
    late, said = labels(script=[slow] * 9)
    assert late == [("text", "label"), (rows[0], "?"), (rows[1], "?")]
    # Any other failure ends it with the same exit code, and KT has said why.
    failed, said = labels(script=[{"response": "", "breaks": True}], ends=1)
    assert failed == [("text", "label")] and said


def test_what_a_script_gets_when_nothing_answers(kt):
    """Without a key at once, offline after a few tries, late with what is there."""

    folder = kt.work / "stuck"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        "name: stuck\nsystem_prompt: You help.\n"
        "tools: [{name: stuck, type: custom, module: ./tool.py, class: stuck}]\n"
    )
    (folder / "tool.py").write_text(STUCK)

    def run(*words: str, creature: str = GENERAL, **env: str) -> tuple[int, str, str]:
        done = subprocess.run(
            [sys.executable, "-m", kt.command, "run", creature, "--no-session", *words],
            env={**kt.env, **env},
            cwd=kt.work,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            timeout=120,
        )
        assert "Traceback" not in done.stderr
        return done.returncode, done.stdout, done.stderr

    slow = [{"response": "Seven jars", "delay_per_chunk": 0.5, "chunk_size": 1}]
    late = ("--task", "Hi", "--task-timeout", "3")
    code, out, err = run(*late, **_model(kt, slow))
    assert code == 124 and out.startswith("S") and "--task-timeout" in err
    code, out, err = run(*late, "--json", **_model(kt, slow))
    assert (code, json.loads(out)["status"]) == (124, "timeout")
    assert run("--task-file", "nowhere.txt")[:2] == (2, "")
    # A tool of somebody else that waits for ever, where nobody can stop it.
    stuck = _model(kt, [{"response": "", "calls": [["stuck", {}]]}])
    code, out, err = run(*late, creature="./stuck", **stuck)
    assert (code, out) == (124, "") and "--task-timeout" in err

    del kt.env["KT_TEST_LLM_SCRIPT"]
    model = ("--llm", "anthropic/claude-sonnet-5.6")
    for more in ((), ("--json",)):
        code, out, err = run("--task", "Hi", *model, *more)
        assert (code, out) == (1, "") and "ANTHROPIC_API_KEY" in err
    away = {"ANTHROPIC_API_KEY": "nobody", "HTTPS_PROXY": "http://127.0.0.1:9"}
    code, out, err = run("--task", "Hi", *model, "--json", **away)
    told = json.loads(out)
    assert (code, told["status"], told["exit_code"]) == (1, "error", 1)
    assert told["error"] and told["error"] in err
    assert "kt config provider outage anthropic on" in told["error"]


@pytest.mark.skipif(not shutil.which("pwsh"), reason="needs PowerShell")
def test_the_scripts_of_powershell(kt):
    def ran(script: Path, ends: int = 0, **env: str):
        done = _sh(kt, "pwsh", "-NoProfile", "-File", str(script), env=kt.env | env)
        assert done.returncode == ends, done.stderr
        return done

    ran(kt.work / "translate.ps1")
    made = sorted(
        path.read_text("utf-8").strip() for path in (kt.work / "de").iterdir()
    )
    assert made == sorted(f"Notiz {n}" for n in "one two three four five six".split())
    nightly = kt.home / "bin" / "nightly.ps1"
    ran(nightly)
    [report] = (kt.work / "reports").glob("*.md")
    assert report.read_text("utf-8").strip() == "Two commits yesterday."
    report.unlink()
    ran(nightly, ends=1, **_model(kt, [{"response": "", "breaks": True}]))
    assert not [*(kt.work / "reports").glob("*.md")]
    assert (kt.work / "reports" / "nightly.log").stat().st_size
