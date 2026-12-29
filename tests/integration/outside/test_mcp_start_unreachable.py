"""``kt mcp-serve start`` when this computer cannot reach the public address."""

import base64
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from kohakuterrarium.hosting.tunnel.ngrok.agent import ngrok_config
from tests.helpers.network.fake_tunnel_programs import TUNNEL_ID, launcher
from tests.helpers.network.ports import free_port
from tests.helpers.waiting import wait_until_sync

SRC = Path(__file__).resolve().parents[3] / "src"
RUNS_HERE = "runs on this computer"
# The longest a start waits when nothing is known about the address.
LONGEST_WAIT_S = 30


@pytest.mark.timeout(300)
def test_a_start_ends_soon_and_the_server_stays(tmp_path):
    """an address of the user's own that KT does not reach: it is started, and how the
    address is, is not known → a tunnel program that ends at once: not started, with what
    is wrong → ngrok and cloudflared say that they are connected: started, whether KT
    reaches the address or not → one loses its connection and gets it again."""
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

    def state():
        return json.loads(cli("status", "--json")[1])

    def starts(command, *, succeeds, public_ready):
        began = time.monotonic()
        cli("status", "--json")
        # How long this computer takes to start the program at all.
        a_look, began = time.monotonic() - began, time.monotonic()
        code, said = cli(command)
        assert code == (not succeeds), said
        assert succeeds == (f"{address[1]}/mcp/" in said) != (RUNS_HERE in said), said
        assert time.monotonic() - began < LONGEST_WAIT_S + 4 * a_look
        now = state()
        assert now["running"] and now["local_ready"], now
        assert now["public_ready"] is public_ready, now
        return said

    address = ("--origin", "https://kt-mcp-test.invalid", "--port", free_port())
    try:
        set_up("--mode", "external", *address)
        assert "not known" in starts("start", succeeds=True, public_ready=None)
        # Python is no ngrok: it ends at once with an error.
        set_up("--mode", "ngrok", "--ngrok-bin", sys.executable)
        assert "exited" in starts("restart", succeeds=False, public_ready=False)

        outside = tmp_path / "outside"
        settings = tmp_path / "ngrok.json"
        settings.write_text(json.dumps(ngrok_config("key-of-the-user")))
        ngrok = ("--ngrok-bin", launcher(outside, "ngrok"), "--ngrok-config", settings)
        set_up("--mode", "ngrok", *ngrok)
        starts("restart", succeeds=True, public_ready=True)
        (outside / "lost").touch()
        wait_until_sync(lambda: state()["state"] == "offline", what="the loss")
        (outside / "again").touch()
        wait_until_sync(lambda: state()["public_ready"], what="the way back")

        credentials = tmp_path / "credentials.json"
        key = base64.b64encode(b"x" * 32).decode()
        about = {"TunnelID": TUNNEL_ID, "TunnelSecret": key, "AccountTag": "account"}
        credentials.write_text(json.dumps(about))
        program = ("--cloudflared-bin", launcher(outside, "cloudflared"))
        named = ("--cloudflare-tunnel-id", TUNNEL_ID)
        kept = ("--cloudflare-credentials", credentials)
        set_up("--mode", "cloudflare", *program, *named, *kept)
        starts("restart", succeeds=True, public_ready=True)
    finally:
        cli("stop")
