"""E2E journey: the ``kt`` command, each step a process of its own.

A person checks the install, finds a package in a marketplace, installs it,
gives its creature a task, reads the session it left, goes on with that
session from a script and in a background server, and removes the package. The marketplace and
the package's git repository are local; the only seam is the model
(``KT_TEST_LLM_SCRIPT``).
"""

import functools
import json
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from tests.e2e._kt import Kt, free_port
from tests.helpers.git_tree import Tree

pytestmark = pytest.mark.timeout(240)

SCRIPT = [
    {"match": "What is new", "response": "The meeting moved to Friday."},
    {"match": "Which day", "response": "Friday, as I said."},
]


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_args) -> None:
        pass


@pytest.fixture
def market(tmp_path):
    """The address of a marketplace that offers ``@helpers`` in version 1.0.0."""
    # ``kt install`` takes an address for git when it ends in ``.git``.
    package = Tree(tmp_path / "helpers.git")
    package.write("kohaku.yaml", "name: helpers\ncreatures:\n  - name: helper\n")
    package.write(
        "creatures/helper/config.yaml", "name: helper\nsystem_prompt: You help.\n"
    )
    package.commit()
    package.git("tag", "v1.0.0")
    folder = tmp_path / "market"
    folder.mkdir()
    (folder / "registry.yaml").write_text(
        "packages:\n  - name: helpers\n    description: helps with meetings\n"
        f"    repo: {package.root.as_uri()}\n    versions:\n      - tag: v1.0.0\n",
        encoding="utf-8",
    )
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(_Quiet, directory=str(folder))
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/registry.yaml"
    server.shutdown()
    server.server_close()


def test_a_person_works_with_the_kt_command(tmp_path, market):
    kt = Kt(tmp_path / "home", SCRIPT)
    kt.env["KT_MARKETPLACE_SOURCES"] = market

    def said(*args, ends=0, lines=""):
        done = kt.run(*args, lines=lines)
        assert done.returncode == ends, f"kt {args}:\n{done.stdout}\n{done.stderr}"
        return done.stdout

    assert "All checks passed" in said("doctor")
    assert "not installed" in said("run", "@helpers/creatures/helper", ends=1)

    # From the marketplace to an answer.
    assert "helps with meetings" in said("marketplace", "search", "meetings")
    said("install", "@helpers")
    assert "helper" in said("list")
    answer = said("run", "@helpers/creatures/helper", "--task", "What is new?")
    assert answer.strip() == "The meeting moved to Friday."

    # The run left one session, and what was said is found in it.
    [saved] = (kt.home / "sessions").glob("*.kohakutr")
    assert "moved to Friday" in said("history", "search", saved.stem, "meeting")

    # A script talks to the creature: lines in, answers out, and the end of the
    # lines ends the command.
    helper = "@helpers/creatures/helper"
    asked = "What is new?\nWhich day?\n"
    answers = "The meeting moved to Friday.\nFriday, as I said.\n"
    assert said("run", helper, "--no-session", lines=asked) == answers
    assert said("run", helper, "--no-session") == ""
    assert said("resume", saved.stem, lines="Which day?\n") == "Friday, as I said.\n"
    # Stopped there, it answers no more.
    for begin in (("run", helper, "--no-session"), ("resume", saved.stem)):
        assert "Friday" not in said(*begin, lines="/stop\nWhich day?\n")

    # A server in the background goes on with it.
    port = free_port()
    said("serve", "start", "--port", str(port))
    try:
        assert str(port) in said("serve", "status")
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

    said("uninstall", "helpers")
    assert "helper" not in said("list")
