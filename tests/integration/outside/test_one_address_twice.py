"""The page and ``kt mcp-serve`` of one KT folder have the same fixed address open.

Both are real; stand-ins play the programs of OpenAI's tunnel and of ngrok.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.hosting.records import write_json
from kohakuterrarium.mcp_server.endpoint import EndpointStore
from tests.helpers.network import fake_tunnel_client
from tests.helpers.network.ports import free_port
from tests.helpers.network.fake_tunnel_programs import launcher

SRC = Path(__file__).resolve().parents[3] / "src"
BASE = "/api/remote-access"
TUNNEL = "tunnel_" + "0123456789abcdef" * 2
OTHER_TUNNEL = "tunnel_" + "fedcba9876543210" * 2
# How the user finds the other program, said by each side.
THE_PAGE, THE_COMMAND = "Phone and remote", "kt mcp-serve stop"


@pytest.fixture
def both(tmp_path, monkeypatch):
    """The page and the command of one folder, and what each of them says."""
    home, project = tmp_path / "home", tmp_path / "project"
    project.mkdir()
    home.mkdir()
    monkeypatch.setenv("KT_CONFIG_DIR", str(home))
    key = tmp_path / "openai.key"
    key.write_text(fake_tunnel_client.KEY)
    # One program each: they would take each other's files.
    programs = [
        str(fake_tunnel_client.launcher(tmp_path / name)) for name in ("a", "b")
    ]
    env = {**os.environ, "PYTHONPATH": str(SRC), "PYTHONUTF8": "1"}

    def cli(*command):
        done = subprocess.run(
            [sys.executable, "-m", "kohakuterrarium", *map(str, command)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            cwd=project,
            timeout=150,
        )
        return done.returncode, done.stdout + done.stderr

    def set_up(*settings):
        code, said = cli("mcp-serve", "setup", "--non-interactive", *settings)
        assert code == 0, said

    def ask(method, path="", body=None):
        answer = page.request(method, BASE + path, json=body)
        assert answer.status_code == 200, answer.text
        return answer.json()

    def until(found, what):
        end = time.monotonic() + 60
        while not (answer := found()):
            assert time.monotonic() < end, what
            time.sleep(0.05)
        return answer

    def stop_other(way):
        return next(w for w in ask("GET")["ways"] if w["id"] == way)["stop_other"]

    def page_is(state):
        settled = until(
            lambda: (now := ask("GET")["agents"])["state"] in ("open", "closed")
            and now,
            f"the page is {state}",
        )
        assert settled["state"] == state, settled

    def command_says(shared):
        def look():
            return json.loads(cli("mcp-serve", "status", "--json")[1])["address_shared"]

        until(lambda: look() is shared, f"address_shared is {shared}")
        assert (THE_PAGE in cli("mcp-serve", "status")[1]) is shared

    app = create_app()
    remote = app.state.remote_access
    ngrok = launcher(tmp_path / "ngrok", "ngrok")
    monkeypatch.setenv("PATH", str(ngrok.parent), prepend=os.pathsep)
    here = {"base_url": "http://127.0.0.1:8001", "client": ("127.0.0.1", 5000)}
    with TestClient(app, **here) as page:
        try:
            ask("POST", "/agents/folders", {"path": str(project)})
            yield SimpleNamespace(
                home=home,
                key=key,
                programs=programs,
                ngrok=ngrok,
                remote=remote,
                cli=cli,
                set_up=set_up,
                ask=ask,
                until=until,
                stop_other=stop_other,
                page_is=page_is,
                command_says=command_says,
            )
        finally:
            cli("mcp-serve", "stop")


@pytest.mark.timeout(120)
def test_both_start_and_say_so(both):
    """another tunnel: nothing is said → the same one: it starts, both say it → stopped:
    its program is gone, the page is quiet → the page comes second: both say it → closed:
    the command is quiet."""
    cli, set_up, ask, until = both.cli, both.set_up, both.ask, both.until
    stop_other, page_is, command_says = both.stop_other, both.page_is, both.command_says
    remote, home = both.remote, both.home
    openai = ["--mode", "openai", "--port", free_port()]
    openai += ["--tunnel-client-bin", both.programs[1]]
    openai += ["--openai-key-file", both.key, "--openai-tunnel-id"]

    tunnel = {"name": TUNNEL, "key": fake_tunnel_client.KEY}
    ask("POST", "/ways/openai/setup", {**tunnel, "program": both.programs[0]})
    ask("POST", "/agents/open", {"way": "openai"})
    page_is("open")

    set_up(*openai, OTHER_TUNNEL)
    code, said = cli("mcp-serve", "start", "--wait", "120")
    assert code == 0 and THE_PAGE not in said, said
    assert stop_other("openai") is None

    set_up(*openai, TUNNEL)
    code, said = cli("mcp-serve", "restart", "--wait", "120")
    assert code == 0 and THE_PAGE in said, said
    command_says(True)
    assert stop_other("openai").startswith(THE_COMMAND)
    assert ask("GET")["agents"]["state"] == "open"

    # An open page is told to ask again, also when nothing else changes.
    seen = remote.version
    client = EndpointStore(home).openai_url_path.read_text()
    assert httpx.get(f"{client}/readyz", trust_env=False).text == "ready"
    assert cli("mcp-serve", "stop")[0] == 0
    with pytest.raises(httpx.TransportError):
        httpx.get(f"{client}/readyz", trust_env=False)
    until(lambda: remote.version > seen, "the page hears of the end")
    assert stop_other("openai") is None

    ask("POST", "/agents/close")
    page_is("closed")
    code, said = cli("mcp-serve", "start", "--wait", "120")
    assert code == 0 and THE_PAGE not in said, said
    assert stop_other("openai") is None
    ask("POST", "/agents/open", {"way": "openai"})
    page_is("open")
    assert stop_other("openai").startswith(THE_COMMAND)
    command_says(True)
    ask("POST", "/agents/close")
    command_says(False)


def test_only_one_of_them_gets_an_ngrok_address(both, tmp_path):
    """The page is refused, and tells which other program has it."""
    set_up, ask, page_is, ngrok = both.set_up, both.ask, both.page_is, both.ngrok
    stop_other, home = both.stop_other, both.home
    origin = ["--origin", "https://calm-owl.invalid"]
    set_up("--mode", "ngrok", *origin, "--ngrok-bin", ngrok, "--port", free_port())
    given = {"key": "k" * 40, "name": "calm-owl.invalid"}
    ask("POST", "/ways/ngrok/setup", given)
    (tmp_path / "ngrok" / "refuse").touch()
    # The records and the lock of a run; a real one never gets ready there.
    store = EndpointStore(home)
    store.save_active("run", store.load())
    write_json(store.runtime_path, {"run_id": "run"})
    with store.instance_lock:
        ask("POST", "/agents/open", {"way": "ngrok"})
        page_is("closed")
        assert ask("GET")["agents"]["reason"] == "ngrok_refused"
        assert stop_other("ngrok").startswith(THE_COMMAND)
    assert stop_other("ngrok") is None
