"""``kt mcp-serve`` behind OpenAI's tunnel, with a stand-in for ``tunnel-client``."""

import json
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from kohakuterrarium.mcp_server.endpoint import EndpointStore
from kohakuterrarium.mcp_server.service import status
from tests.helpers import fake_tunnel_client
from tests.helpers.waiting import wait_until_sync

TUNNEL = "tunnel_" + "0123456789abcdef" * 2
SRC = Path(__file__).resolve().parents[2] / "src"


@pytest.mark.xdist_group("mcp-subprocess")
@pytest.mark.timeout(600)
def test_a_session_behind_openais_tunnel(tmp_path):
    home, project = tmp_path / "home", tmp_path / "project"
    home.mkdir()
    project.mkdir()
    (project / "note.txt").write_text("hello")
    # Python runs this file for ``<program> run ...``.
    shutil.copy(fake_tunnel_client.__file__, home / "run")
    key = tmp_path / "openai.key"
    store = EndpointStore(home)
    env = {
        **os.environ,
        "PYTHONPATH": str(SRC),
        "KT_CONFIG_DIR": str(home),
        "OPENAI_API_KEY": "another-key",
        "MCP_COMMAND": "another-server",
        "HARPOON_TARGETS": "another-target",
        "TUNNEL_CLIENT_HTTP_PROXY": "http://proxy.invalid:1",
    }

    def cli(*command):
        done = subprocess.run(
            [sys.executable, "-m", "kohakuterrarium", "mcp-serve", *map(str, command)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**env, "PYTHONUTF8": "1"},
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

    def ask_from_chatgpt(tool, **arguments):
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool, "arguments": arguments},
        }
        base = store.openai_url_path.read_text()
        answer = httpx.post(base + "/ask", json=body, timeout=60, trust_env=False)
        return answer.json()["result"]["structuredContent"]

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    choose = ["setup", "--non-interactive", "--mode", "openai", "--port", port]
    choose += ["--tunnel-client-bin", sys.executable, "--openai-tunnel-id"]

    # Nothing is saved until the tunnel, the key and the program are all there.
    key.write_bytes("\ufeffsk-stand-in".encode("utf-16-le"))
    for wrong, reason in (
        ([*choose, TUNNEL], "key file"),
        ([*choose, TUNNEL, "--openai-key-file", key], "plain text"),
        ([*choose, "my-tunnel", "--openai-key-file", key], "tunnel ID"),
        ([*choose, TUNNEL, "--origin", "https://a.example"], "--origin"),
    ):
        code, said = cli(*wrong)
        assert code == 1 and reason in said, said
        assert not store.record_path.exists()
    key.write_text(fake_tunnel_client.KEY + "\n")
    code, said = cli(*choose, TUNNEL, "--openai-key-file", key)
    assert code == 0 and TUNNEL in said, said
    secret = store.load().secret
    assert cli("workspace", "add", "project", ".")[0] == 0

    try:
        # Without a public address, ``start`` is ready once OpenAI answers the client.
        code, said = cli("start", "--wait", "120")
        assert code == 0 and TUNNEL in said and secret not in said, said
        code, said = cli("url")
        assert code == 0 and said.split()[-1] == TUNNEL and secret not in said
        online = settled(lambda s: s["state"] == "ready")
        assert online["tunnel_state"] == "online" and online["public_origin"] is None

        # The client got the secret where neither its log nor other programs show it,
        # and nothing that was meant for another client.
        seen = json.loads((home / "client-seen.json").read_text())
        assert secret not in seen["env"]["MCP_SERVER_URL"]
        assert secret not in " ".join(seen["argv"])
        assert secret not in (store.directory / "tunnel.log").read_text()
        assert "another-" not in json.dumps(seen["env"])
        assert "TUNNEL_CLIENT_HTTP_PROXY" not in seen["env"]
        assert seen["env"]["CONTROL_PLANE_HTTP_PROXY"] == "http://proxy.invalid:1"

        listed = ask_from_chatgpt("workspaces")["workspaces"]
        assert [entry["workspace_id"] for entry in listed] == ["project"]
        tree = ask_from_chatgpt("tree", workspace_id="project")
        assert "note.txt" in tree["output"]

        # A key that OpenAI refuses is said as that; the server keeps running.
        answers = home / "openai-answers.json"
        answers.write_text(json.dumps({"http_status": 401}))
        refused = settled(lambda s: not s["public_ready"])
        assert refused["local_ready"] and "401" in refused["error"]
        answers.write_text(json.dumps({"failure_category": "network_error"}))
        settled(lambda s: "network_error" in (s["error"] or ""))
        answers.unlink()
        again = settled(lambda s: s["public_ready"])
        assert again["instance_id"] == online["instance_id"]

        # Another mode needs its address again and keeps nothing of this one.
        code, said = cli("setup", "--non-interactive", "--mode", "external")
        assert code == 1 and "--origin" in said, said
        code, said = cli(
            *("setup", "--non-interactive", "--mode", "external"),
            *("--origin", "https://kt.invalid"),
        )
        assert code == 0, said
        saved = json.loads(store.record_path.read_text())
        assert not [name for name in saved if "openai" in name or "client" in name]
        assert store.load().secret == secret
        # Until the restart, the running server is still the one behind the tunnel.
        assert cli("url")[1].split()[-1] == TUNNEL
        assert cli("url", "--configured")[1].strip() == store.load().url
        client = store.openai_url_path.read_text()
    finally:
        cli("stop")
    assert status(store)["state"] == "stopped"
    with pytest.raises(httpx.TransportError):
        httpx.get(client + "/readyz", trust_env=False)
