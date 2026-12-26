"""``kt mcp-serve start`` with nothing before it: a temporary address for this folder."""

import json
import os
import socket
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from kohakuterrarium.mcp_server.endpoint import EndpointStore
from kohakuterrarium.mcp_server.service import status
from tests.helpers.network.ports import free_port
from tests.helpers.network.fake_tunnel_programs import NAME, about, launcher
from tests.helpers.waiting import wait_until_sync

ROOT = Path(__file__).resolve().parents[3]

# Python loads this file in every KT process of the test: an internet that has only a
# name service and what the stand-in of cloudflared leads here. ``internet.log`` keeps
# what was looked up and visited.
INTERNET = """
import json, os
from pathlib import Path
import httpx

folder = Path(os.environ["KT_TEST_INTERNET"])


def note(what, name):
    with (folder / "internet.log").open("a") as log:
        log.write(f"{what} {name}\\n")


class Internet(httpx.AsyncBaseTransport):
    async def handle_async_request(self, request):
        host = request.url.host
        if host == "1.1.1.1":
            if request.url.params["type"] != "A":
                return httpx.Response(200, json={"Status": 0})
            note("known", request.url.params["name"])
            answer = {"Status": 0, "Answer": [{"data": "104.16.0.1"}]}
            return httpx.Response(200, json=answer)
        if not host.endswith(".trycloudflare.com"):
            raise httpx.ConnectError("no such host in this test")
        note("visited", host)
        port = json.loads((folder / "about.json").read_text())["port"]
        here = request.url.copy_with(scheme="http", host="127.0.0.1", port=port)
        sent = httpx.Request(
            request.method, here, headers=request.headers, stream=request.stream
        )
        return await httpx.AsyncHTTPTransport().handle_async_request(sent)


class Client(httpx.AsyncClient):
    def __init__(self, **options):
        super().__init__(**{**options, "transport": Internet()})


httpx.AsyncClient = Client
"""


@pytest.fixture
def endpoint(tmp_path):
    """The command in a folder of its own, with an internet of its own."""
    outside, site, project = (tmp_path / n for n in ("outside", "site", "my project"))
    for folder in (outside, site, project):
        folder.mkdir()
    (project / "note.txt").write_text("hello")
    (site / "sitecustomize.py").write_text(INTERNET)
    store = EndpointStore(tmp_path / "home")
    env = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join([str(site), str(ROOT / "src")]),
        "PYTHONUTF8": "1",
        "KT_CONFIG_DIR": str(store.home_dir),
        "KT_TEST_INTERNET": str(outside),
        "PATH": str(tmp_path / "nothing"),
    }

    def cli(*command):
        done = subprocess.run(
            [sys.executable, "-m", "kohakuterrarium", "mcp-serve", *map(str, command)],
            capture_output=True,
            stdin=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            env=env,
            cwd=project,
            timeout=150,
        )
        return done.returncode, done.stdout + done.stderr

    def settled(predicate):
        last = {}

        def poll():
            last.clear()
            last.update(status(store))
            return predicate(last)

        wait_until_sync(poll, interval=0.1, what="endpoint state")
        return last

    def url_in(said):
        (line,) = [word for word in said.split() if "/mcp/" in word]
        return line

    def ask(url, tool, **arguments):
        """A client somewhere else, whose way ends at the stand-in's port."""
        host, _, path = url.removeprefix("https://").partition("/")
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool, "arguments": arguments},
        }
        return httpx.post(
            f"http://127.0.0.1:{about(outside)['port']}/{path}",
            json=body,
            headers={"Host": host, "Accept": "application/json, text/event-stream"},
            timeout=60,
            trust_env=False,
        )

    def install():
        env["PATH"] = str(launcher(outside, "cloudflared").parent)

    yield SimpleNamespace(
        outside=outside,
        store=store,
        cli=cli,
        settled=settled,
        url_in=url_in,
        ask=ask,
        install=install,
    )
    cli("stop")
    assert status(store)["state"] == "stopped"


@pytest.mark.timeout(120)
def test_one_command_opens_a_temporary_address(endpoint):
    cli, store, outside = endpoint.cli, endpoint.store, endpoint.outside
    settled, url_in, ask = endpoint.settled, endpoint.url_in, endpoint.ask
    code, said = cli("status")
    assert code == 0 and "stopped" in said, said

    endpoint.install()
    code, said = cli("start", "--wait", "120")
    assert code == 0, said
    url = url_in(said)
    secret = url.rpartition("/")[2]
    assert url == f"https://{NAME}.trycloudflare.com/mcp/{secret}"
    assert "my-project" in said
    # Nobody looked the address up before its name was known.
    events = (outside / "internet.log").read_text().splitlines()
    host = f"{NAME}.trycloudflare.com"
    assert events[:2] == [f"known {host}", f"visited {host}"]
    assert secret not in json.dumps(about(outside))

    tree = ask(url, "tree", workspace_id="my-project").json()["result"]
    assert "note.txt" in tree["structuredContent"]["output"]
    elsewhere = url.replace(NAME, "somebody-else")
    assert ask(elsewhere, "workspaces").status_code == 421
    assert cli("url") == (0, url + "\n")
    first = settled(lambda s: s["state"] == "ready")
    assert first["public_origin"] == url.partition("/mcp/")[0]
    assert not first["restart_required"] and not first["address_changed"]

    # cloudflared ends by itself: the same server gets another address.
    (outside / "name").write_text("red-dog-three-four")
    (outside / "end").touch()
    settled(lambda s: not s["public_ready"])
    (outside / "end").unlink()
    again = settled(lambda s: s["public_ready"])
    assert again["instance_id"] == first["instance_id"]
    moved = url.replace(NAME, "red-dog-three-four")
    assert cli("url") == (0, moved + "\n")
    assert "replace the URL" in cli("status")[1]
    assert ask(moved, "workspaces").status_code == 200
    assert ask(url, "workspaces").status_code == 421

    # A restart stays temporary, with a new address and a new secret.
    (outside / "name").write_text("green-owl-five-six")
    code, said = cli("restart", "--wait", "120")
    assert code == 0 and "replace the URL" in said, said
    restarted = url_in(said)
    assert restarted.startswith("https://green-owl-five-six.trycloudflare.com/")
    assert secret not in restarted
    assert ask(restarted, "workspaces").status_code == 200

    assert cli("stop")[0] == 0
    port = about(outside)["port"]
    with pytest.raises(httpx.TransportError):
        httpx.get(f"http://127.0.0.1:{port}/", trust_env=False)
    code, said = cli("url")
    assert code == 1 and "https://" not in said
    assert not store.record_path.exists()


@pytest.mark.timeout(120)
def test_a_saved_setup_stays_beside_a_temporary_run(endpoint):
    cli, store, settled = endpoint.cli, endpoint.store, endpoint.settled
    url_in, ask = endpoint.url_in, endpoint.ask
    endpoint.install()
    # With a saved setup it is a run beside it, and the setup stays as it is.
    options = ("setup", "--non-interactive", "--port", free_port(), "--mode")
    assert cli(*options, "external", "--origin", "https://kt.example.com")[0] == 0
    saved = store.record_path.read_bytes()
    with socket.socket() as other:
        # Its port is taken by the time it wants to have it, and it takes another one.
        other.bind(("127.0.0.1", store.load().port))
        other.listen()
        code, said = cli("start", "--temporary", "--wait", "120")
    assert code == 0 and store.load().secret not in said, said
    runs = settled(lambda s: s["state"] == "ready")
    assert not runs["restart_required"] and runs["port"] != store.load().port
    assert ask(url_in(said), "workspaces").status_code == 200
    assert store.record_path.read_bytes() == saved
    assert cli("url", "--configured")[1].startswith("https://kt.example.com/mcp/")
    assert cli("stop")[0] == 0

    # Saved as the way in, it keeps its secret and gets its address at the start.
    assert cli(*options, "cloudflare-quick")[0] == 0
    code, said = cli("start", "--wait", "120")
    assert code == 0 and store.load().secret in url_in(said), said
    assert not settled(lambda s: s["state"] == "ready")["restart_required"]
