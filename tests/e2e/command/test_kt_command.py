"""E2E journey: the ``kt`` command, each step a process of its own.

A person finds a package in a marketplace, gives its creature a task, talks to it from
a script, goes on with its session in a server, and removes the package. The marketplace
and the package's git repository are local; the only seam is the model
(``KT_TEST_LLM_SCRIPT``).
"""

import json
import signal
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from functools import partial

import httpx
import pytest
from websockets.sync.client import connect

from kohakuterrarium.session.store import SessionStore
from tests.e2e._kt import Kt, Server, free_port
from tests.helpers.network.broken_off import break_off
from tests.helpers.packages.market import market
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

HELPER = "@helpers/creatures/helper"
SCRIPT = [
    {"match": "What is new", "response": "The meeting moved to Friday."},
    {"match": "Are you both there", "response": "Both of us."},
    {"match": "Which day", "response": "Friday, as I said."},
    {"match": "Are you asleep", "response": "", "breaks": True},
    {"match": "Are you asleep", "response": "Only dozing."},
    # One process says each of these once, and a server is asked more often.
    *[{"match": "Which day", "response": "Friday, as I said."}] * 3,
    {"match": "What is new", "response": "The meeting moved to Friday."},
    {
        "match": "Book the room",
        "response": "",
        "calls": [["ask", {"title": "Which room?", "wait": True}]],
    },
    {"match": "The small one", "response": "The small room is booked."},
]
ASKED = "What is new?\nWhich day?\n"
ANSWERS = "The meeting moved to Friday.\nFriday, as I said.\n"

HELPERS = {
    "kohaku.yaml": "name: helpers\ncreatures:\n  - name: helper\n  - name: plain\n",
    "creatures/plain/config.yaml": "name: plain\nsystem_prompt: You help.\n",
    "creatures/helper/config.yaml": (
        "name: helper\nsystem_prompt: You help.\ntools: [ask]\n"
        "controller: {outage: {first_wait: 0}}\n"
    ),
    "creatures/helper/prompts/skills/ask.md": "Which $0, please? Which $ARGUMENTS?\n",
}

# A page whose threads wait for something that never comes, as for a folder on a computer
# that is off: one in the server and one beside the creatures.
HOLDS = {
    "kohaku.yaml": "name: holds\nui: {api: 'holds_page:router', node: holds_node}\n",
    "holds_node.py": (
        "import asyncio, threading\n\nasync def hold(engine):\n"
        "    loop = asyncio.get_running_loop()\n"
        "    loop.run_in_executor(None, threading.Event().wait)\n"
        "    return 'held'\n"
    ),
    "holds_page.py": (
        "from fastapi import APIRouter, Depends\n"
        "from kohakuterrarium.api.ext import package_node\n"
        "from holds_node import hold\n\nrouter = APIRouter()\n\n"
        "@router.get('/hold')\nasync def both(node=Depends(package_node)):\n"
        "    return [await hold(None), await node.call('hold')]\n"
    ),
}


@pytest.fixture
def kt(tmp_path):
    """It is used in a folder whose files are called like libraries of KT."""
    kt, read = Kt(tmp_path / "home", SCRIPT), tmp_path / "read"
    for name in ("click", "httpx", "platform", "psutil", "yaml"):
        note = f"open({str(read)!r}, 'a').write('{name} ')\nraise ImportError\n"
        (kt.work / f"{name}.py").write_text(note, "utf-8")
    yield kt
    assert not read.exists(), read.read_text("utf-8")


def _said(kt, *args, ends=0, lines=""):
    done = kt.run(*args, lines=lines)
    assert done.returncode == ends, f"kt {args}:\n{done.stdout}\n{done.stderr}"
    return done.stdout


@pytest.fixture
def said(kt):
    return partial(_said, kt)


@pytest.fixture
def helpers(tmp_path, kt):
    """A marketplace with the package ``helpers``."""
    with market(tmp_path, "helpers", HELPERS, "helps with meetings") as address:
        kt.env["KT_MARKETPLACE_SOURCES"] = address
        yield


@pytest.fixture
def installed(helpers, said):
    said("install", "@helpers")


@pytest.fixture
def saved(installed, said, kt):
    """The session that an answer of the helper left."""
    said("run", HELPER, "--task", "What is new?")
    [saved] = (kt.home / "sessions").glob("*.kohakutr")
    return saved


def _lines_to(kt: Kt, *args: str) -> subprocess.Popen:
    """A command whose standard input stays open, as that of a pipe."""
    return subprocess.Popen(
        [sys.executable, "-m", kt.command, *args],
        env=kt.env,
        cwd=kt.work,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        encoding="utf-8",
        # A console of its own, without a window.
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def _interrupt(process: subprocess.Popen) -> None:
    """Ctrl+C; on Windows Ctrl+Break in its console, which no process inherits as off."""
    if sys.platform != "win32":
        process.send_signal(signal.SIGINT)
        return
    press = (
        "import ctypes, sys; k = ctypes.windll.kernel32; k.FreeConsole(); "
        "assert k.AttachConsole(int(sys.argv[1])); k.GenerateConsoleCtrlEvent(1, 0)"
    )
    subprocess.run([sys.executable, "-c", press, str(process.pid)], timeout=30)


def _answer(server: Server, session: str, text: str) -> None:
    """Answer the one open question of a session as the page does."""
    [row] = server.get("/api/sessions/open", running=True)
    [asked] = row["questions"]
    [creature] = server.get(f"/api/sessions/active/{session}/creatures")
    chat = f"/ws/sessions/{session}/creatures/{creature['creature_id']}/chat"
    with connect(server.url.replace("http", "ws") + chat) as page:
        reply = {"type": "ui_reply", "event_id": asked["id"], "action_id": "submit"}
        page.send(json.dumps({**reply, "values": {"text": text}}))
        while json.loads(page.recv(20)).get("type") != "ui_reply_ack":
            pass


def test_a_package_is_found_used_and_removed(helpers, said, kt):
    assert "All checks passed" in said("doctor")
    missing = kt.run("run", HELPER)
    assert missing.returncode == 1 and "kt install @helpers" in missing.stderr
    slip = kt.run("resume", "--last", "--task", "Hi", "--nonsense")
    assert slip.returncode == 2 and "usage: kt resume" in slip.stderr

    # From the marketplace to an answer.
    assert "helps with meetings" in said("marketplace", "search", "meetings")
    said("install", "@helpers")
    assert "helper" in said("list")
    answer = said("run", HELPER, "--task", "What is new?")
    assert answer.strip() == "The meeting moved to Friday."

    # A task is a line of a chat: a skill gets its words, a command says its result.
    once = ("run", "@helpers/creatures/helper", "--no-session", "--task")
    for first_turn_only in ((), ("--task-background-wait", "0")):
        done = said(*once, "/ask day", *first_turn_only)
        assert done.strip() == "Friday, as I said."
    assert "ask" in said(*once, "/skill list")

    # The run left one session, and what was said is found in it.
    [saved] = (kt.home / "sessions").glob("*.kohakutr")
    assert "moved to Friday" in said("history", "search", saved.stem, "meeting")

    said("uninstall", "helpers")
    assert "helper" not in said("list")


def test_the_terminal_holds_what_a_person_needs(installed, said, kt):
    keys = kt.home / "kt" / "api_keys.yaml"
    before = keys.read_bytes()
    for command in (("login",), ("config", "login")):
        said(*command, "grok-subscription", lines="unused-key\n", ends=1)
        assert keys.read_bytes() == before

    # The terminal holds what a person needs; the log is there when it is asked for.
    task = (
        "run",
        HELPER,
        "--no-session",
        "--task",
        "What is new?",
    )
    quiet = kt.run(*task).stderr
    assert not quiet, quiet
    for asked in (("--log-level", "INFO"), ("--log-stderr", "on")):
        assert "[INFO]" in kt.run(*task, *asked).stderr

    # While the model does not answer it says so once, beside the answer.
    waited = kt.run(*task[:-1], "Are you asleep?")
    assert waited.stdout.strip() == "Only dozing."
    assert len(waited.stderr.splitlines()) == 1 and "1 of 20" in waited.stderr

    # A creature without a setting for it does not wait where no person is.
    plain = ("run", "@helpers/creatures/plain", "--no-session")
    ask, line = ("--task", "Are you asleep?"), "Are you asleep?\n"
    assert said(*plain, *ask, ends=1) == ""
    assert "dozing" not in said(*plain, ends=1, lines=line)
    assert "off" in said("config", "provider", "outage", "openai", "off")
    assert "openai" in said("config", "provider", "outage")


def test_a_script_talks_to_a_creature(saved, said, kt):
    # A script talks to the creature: lines in, answers out, and the end of the
    # lines ends the command.
    assert said("run", HELPER, "--no-session", lines=ASKED) == ANSWERS
    assert said("run", HELPER, "--no-session") == ""
    assert said("resume", saved.stem, lines="Which day?\n") == "Friday, as I said.\n"
    # Two sessions fit: nobody is there to choose, and the pipe is no answer to that.
    said("run", HELPER, "--task", "What is new?")
    for asked in (("What is new",), ()):
        task = ("resume", *asked, "--task", "Which day?", "--json")
        unclear = kt.run(*task, lines="1\n")
        assert (unclear.returncode, unclear.stdout) == (2, ""), unclear.stderr
        assert saved.stem in unclear.stderr and "terminal" in unclear.stderr
    told = json.loads(said("resume", saved.stem, *task[1:]))
    assert told["answer"] == "Friday, as I said."
    # Stopped there, it answers no more.
    for begin in (("run", HELPER, "--no-session"), ("resume", saved.stem)):
        assert "Friday" not in said(*begin, lines="/stop\nWhich day?\n")


def test_a_server_in_the_background_goes_on_with_a_session(saved, said, kt):
    def answers_saved() -> list[str]:
        with closing(SessionStore.open_readonly(saved)) as store:
            events = store.get_resumable_events("helper")
        return [e["content"] for e in events if e["type"] == "text_chunk"]

    port = free_port()
    kt.env["KT_AUTH_MULTI_USER"] = "requierd"
    assert "KT_AUTH_MULTI_USER=requierd" in said("serve", "start", "--port", str(port))
    try:
        assert str(port) in said("serve", "status")
        assert said("doctor").count("KT_AUTH_MULTI_USER=requierd") == 1
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=60) as http:
            resumed = http.post(f"/api/sessions/{saved.stem}/resume", json={})
            assert resumed.status_code == 200, resumed.text
            session = resumed.json()["instance_id"]
            [creature] = http.get(f"/api/sessions/active/{session}/creatures").json()
            at = f"/api/sessions/{session}/creatures/{creature['creature_id']}"
            replied = http.post(f"{at}/chat", json={"message": "Which day?"})
            assert replied.json() == {"response": "Friday, as I said."}
            history = http.get(f"{at}/history", params={"stream": "snapshot"}).json()
            assert "The meeting moved to Friday." in json.dumps(history)
            # A script goes on with it there, by a task or by its lines.
            again = ("resume", saved.stem)
            assert said(*again, "--task", "Which day?") == "Friday, as I said.\n"
            assert said(*again, lines=ASKED) == ANSWERS
            told = json.loads(said(*again, "--task", "What is new?", "--json"))
            assert told["answer"] == "The meeting moved to Friday."
            assert told["status"] == "ok" and told["session"] == str(saved)
            before = answers_saved()
            # Another program has the file while something is said and KT is stopped.
            with closing(sqlite3.connect(saved, isolation_level=None)) as other:
                other.execute("BEGIN IMMEDIATE")
                replied = http.post(f"{at}/chat", json={"message": "Which day?"})
                late = replied.json()["response"]
                stopped = said("serve", "stop")
    finally:
        said("serve", "stop")
    [kept] = (kt.home / "kt" / "unsaved").iterdir()
    assert str(saved) in stopped and str(kept) in stopped
    # The next start puts it into the session.
    said("serve", "start", "--port", str(port))
    try:
        assert late and not kept.exists()
        assert answers_saved() == [*before, late]
        # The button of the page that starts it anew, as after an update.
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=60) as http:

            def process() -> int:
                try:
                    about = http.get("/api/catalog/server-info/diagnostics").json()
                except httpx.HTTPError:
                    return 0
                return about["daemon"]["pid"]

            first = process()
            assert http.post("/api/app/restart").json() == {"ok": True}
            wait_until_sync(
                lambda: process() not in (0, first), what="the new server", timeout=90
            )
        assert str(port) in said("serve", "status")
    finally:
        assert str(saved) not in said("serve", "stop")
    with pytest.raises(httpx.ConnectError):
        httpx.get(f"http://127.0.0.1:{port}/healthz")


def test_a_server_in_a_terminal_is_found_by_the_same_commands(saved, said, kt):
    # One in a terminal is found by the same commands; a second one leaves it be.
    page = kt.home / "kt" / "packages" / "holds"
    (page / "ui").mkdir(parents=True)
    for name, text in HOLDS.items():
        (page / name).write_text(text, encoding="utf-8")
    kt.env["KT_NODE_PROCESS"] = "separate"
    with kt.serve() as server:
        # Browsers that are closed while they connect; it goes on answering.
        with ThreadPoolExecutor(4) as closed:
            list(closed.map(break_off, [server.port] * 4, [100] * 4))
        assert server.url in said("serve", "status")
        # Beside the creatures, in a process of their own, it is the same.
        there = server.post(f"/api/sessions/{saved.stem}/resume", {})["instance_id"]
        given = ("resume", saved.stem, "--task")
        assert said(*given, "/ask day") == "Friday, as I said.\n"
        assert "ask" in said(*given, "/skill list")
        refused = kt.run(*given, "Which day?", "--llm", "no-such")
        assert (refused.returncode, refused.stdout) == (1, "")
        assert server.url in refused.stderr and "no-such" in refused.stderr
        # What it asks waits for the person at the page; the command goes on with that.
        with kt.start(*given, "Book the room") as booking:
            wait_until_sync(
                lambda: "Which room?" in booking.said(), what="the question", timeout=60
            )
            _answer(server, there, "The small one")
            assert booking.process.wait(60) == 0, booking.said()
            assert "The small room is booked." in booking.said()
        # Ctrl+C ends it, also while who gives the lines is silent.
        with _lines_to(kt, "resume", saved.stem) as asking:
            asking.stdin.write("Which day?\n")
            asking.stdin.flush()
            assert asking.stdout.readline() == "Friday, as I said.\n"
            _interrupt(asking)
            assert asking.wait(30) == 130
        [talks] = server.get(f"/api/sessions/active/{there}/creatures")
        assert talks["running"]
        with kt.serve() as beside:
            shown = said("serve", "status")
            assert server.url in shown and beside.url not in shown
        # On a port that is taken it runs on the next one, and says why.
        with kt.start("serve", "start", "-f", "--port", str(server.port)) as moved:
            told = f"Port {server.port} is used by another KT, at {server.url}"
            wait_until_sync(lambda: told in moved.said(), what=told, timeout=90)
        # A thread that still waits for something does not hold up the end.
        assert server.get("/api/ext/holds/hold") == ["held", "held"]
        assert "did not end" not in said("serve", "stop")
        assert server.process.wait(30) == 0
    del kt.env["KT_NODE_PROCESS"]
    assert server.url not in said("serve", "status")


def test_what_stops_a_run_is_said_with_its_place(tmp_path, said, kt):
    # What stops a run is said once.
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "config.yaml").write_text(
        "name: broken\ntools: [{name: bash, doc_mode: sideways}]\n"
    )
    done = kt.run("run", str(broken))
    assert done.returncode == 1
    assert (done.stdout + done.stderr).count("sideways") == 1, done.stderr

    # A slip in the config is told with its file and place by both commands.
    config = broken / "config.yaml"
    config.write_text("name: broken\ntriggers: [timer, channel]\ntols: [read]\n")
    for ask in (("run", str(broken), "--task", "Hi"), ("doctor", str(broken))):
        done = kt.run(*ask)
        there = done.stdout + done.stderr
        assert done.returncode == 1 and "Traceback" not in there
        assert str(config) in there and "triggers[1]" in there
    config.write_text("name: broken\ntriggers: [timer]\ntols: [read]\n")
    assert "`tools`" in said("doctor", str(broken))

    # A task without one of its servers has its answer, and beside it what is missing.
    config.write_text(
        "name: broken\nmcp_servers:\n"
        "  - {name: files, transport: stdio, command: no-such-program}\n"
    )
    done = kt.run("run", str(broken), "--no-session", "--task", "Which day?")
    assert (done.returncode, done.stdout) == (0, "Friday, as I said.\n"), done.stderr
    assert "no-such-program" in done.stderr

    # A recipe is checked as a team: what its members name in vain, and whose config it is.
    team = tmp_path / "team"
    team.mkdir()
    (team / "terrarium.yaml").write_text(
        "terrarium:\n  name: pair\n  channels: {tasks: To do}\n  creatures:\n"
        "    - {name: ann, privileged: true, output_wiring: [bem]}\n"
        "    - {name: ben, tols: [read], channels: {listen: [taks]}}\n"
    )
    checked = said("doctor", str(team))
    ran = kt.run("run", str(team), "--no-session", lines="Are you both there?\n")
    assert "Both of us." in ran.stdout, ran.stderr
    for there in (checked, ran.stderr):
        assert "'bem'" in there and "'taks'" in there and "`tools`" in there
        assert there.count("terrarium.yaml") == 3

    # A creature with an input of its own shows its errors there too.
    (broken / "config.yaml").write_text(
        "name: broken\ninput: {type: custom, module: ./gone.py, class: Gone}\n"
    )
    assert "gone.py" in kt.run("run", str(broken), "--no-session").stderr
