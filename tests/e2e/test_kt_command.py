"""E2E journey: the ``kt`` command, each step a process of its own.

A person finds a package in a marketplace, gives its creature a task, talks to it from
a script, goes on with its session in a server, and removes the package. The marketplace
and the package's git repository are local; the only seam is the model
(``KT_TEST_LLM_SCRIPT``).
"""

import json
from functools import partial

import httpx
import pytest

from tests.e2e._kt import Kt, free_port
from tests.helpers.market import market

pytestmark = pytest.mark.timeout(240)

HELPER = "@helpers/creatures/helper"
SCRIPT = [
    {"match": "What is new", "response": "The meeting moved to Friday."},
    {"match": "Which day", "response": "Friday, as I said."},
    {"match": "Are you asleep", "response": "", "breaks": True},
    {"match": "Are you asleep", "response": "Only dozing."},
]


HELPERS = {
    "kohaku.yaml": "name: helpers\ncreatures:\n  - name: helper\n  - name: plain\n",
    "creatures/plain/config.yaml": "name: plain\nsystem_prompt: You help.\n",
    "creatures/helper/config.yaml": (
        "name: helper\nsystem_prompt: You help.\n"
        "controller: {outage: {first_wait: 0}}\n"
    ),
}


@pytest.fixture
def kt(tmp_path):
    return Kt(tmp_path / "home", SCRIPT)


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


def test_a_package_is_found_used_and_removed(helpers, said, kt):
    assert "All checks passed" in said("doctor")
    assert "not installed" in said("run", HELPER, ends=1)

    # From the marketplace to an answer.
    assert "helps with meetings" in said("marketplace", "search", "meetings")
    said("install", "@helpers")
    assert "helper" in said("list")
    answer = said("run", HELPER, "--task", "What is new?")
    assert answer.strip() == "The meeting moved to Friday."

    # The run left one session, and what was said is found in it.
    [saved] = (kt.home / "sessions").glob("*.kohakutr")
    assert "moved to Friday" in said("history", "search", saved.stem, "meeting")

    said("uninstall", "helpers")
    assert "helper" not in said("list")


def test_the_terminal_holds_what_a_person_needs(installed, said, kt):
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


def test_a_script_talks_to_a_creature(saved, said):
    # A script talks to the creature: lines in, answers out, and the end of the
    # lines ends the command.
    asked = "What is new?\nWhich day?\n"
    answers = "The meeting moved to Friday.\nFriday, as I said.\n"
    assert said("run", HELPER, "--no-session", lines=asked) == answers
    assert said("run", HELPER, "--no-session") == ""
    assert said("resume", saved.stem, lines="Which day?\n") == "Friday, as I said.\n"
    # Stopped there, it answers no more.
    for begin in (("run", HELPER, "--no-session"), ("resume", saved.stem)):
        assert "Friday" not in said(*begin, lines="/stop\nWhich day?\n")


def test_a_server_in_the_background_goes_on_with_a_session(saved, said, kt):
    # A server in the background goes on with it.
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
            replied = http.post(
                f"/api/sessions/{session}/creatures/{creature['creature_id']}/chat",
                json={"message": "Which day?"},
            )
            assert replied.json() == {"response": "Friday, as I said."}
            history = http.get(
                f"/api/sessions/{session}/creatures/{creature['creature_id']}/history",
                params={"stream": "snapshot"},
            ).json()
            assert "The meeting moved to Friday." in json.dumps(history)
    finally:
        said("serve", "stop")
    with pytest.raises(httpx.ConnectError):
        httpx.get(f"http://127.0.0.1:{port}/healthz")


def test_a_server_in_a_terminal_is_found_by_the_same_commands(said, kt):
    # One in a terminal is found by the same commands; a second one leaves it be.
    with kt.serve() as server:
        assert server.url in said("serve", "status")
        with kt.serve() as beside:
            shown = said("serve", "status")
            assert server.url in shown and beside.url not in shown
        said("serve", "stop")
        assert server.process.wait(20) == 0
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

    # A creature with an input of its own shows its errors there too.
    (broken / "config.yaml").write_text(
        "name: broken\ninput: {type: custom, module: ./gone.py, class: Gone}\n"
    )
    assert "gone.py" in kt.run("run", str(broken), "--no-session").stderr
