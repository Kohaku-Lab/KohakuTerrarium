"""A KT process answers from ``KT_TEST_LLM_SCRIPT`` and calls no provider.

Its creature names a provider on this machine and has a key for it. That
provider records what reaches it; the control case shows it is reached when the
variable is absent. ``kt serve`` is started like this by every e2e journey.
"""

import json
import os
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler

import httpx
import pytest

from kohakuterrarium.llm.scripted_model import SCRIPT_ENV
from tests.helpers.local_http import LocalHTTPServer

pytestmark = pytest.mark.timeout(180)

KT = [sys.executable, "-m", "kohakuterrarium"]


@pytest.fixture
def provider():
    """A provider endpoint on this machine; yields its URL and the paths asked of it."""
    asked: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            asked.append(self.path)
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b'{"error": {"message": "recorded"}}')

        def log_message(self, *args):
            pass

    server = LocalHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/v1", asked
    server.shutdown()
    server.server_close()


@pytest.fixture
def world(tmp_path, provider):
    """The creature, the environment of a KT process and the provider's record."""
    url, asked = provider
    creature = tmp_path / "probe"
    creature.mkdir()
    (creature / "config.yaml").write_text(
        "name: probe\nsystem_prompt: hi\ntools: []\nsubagents: []\n"
        "input: {type: none}\noutput: {type: none}\n"
        f"controller: {{model: real-model, api_key_env: PROBE_API_KEY, base_url: '{url}'}}\n",
        encoding="utf-8",
    )
    script = tmp_path / "script.json"
    script.write_text(json.dumps({"script": ["SCRIPTED REPLY"]}), encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}
    env |= {
        "HOME": str(tmp_path),
        "USERPROFILE": str(tmp_path),
        "KT_CONFIG_DIR": str(tmp_path / "kt"),
        "KT_SESSION_DIR": str(tmp_path / "sessions"),
        "PROBE_API_KEY": "fake-key",
        SCRIPT_ENV: str(script),
    }
    return creature, env, asked


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _run_task(creature, env):
    return subprocess.run(
        [*KT, "run", str(creature), "--task", "hello", "--task-timeout", "60"],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )


def test_run_uses_the_script_and_without_it_the_provider(world):
    creature, env, asked = world
    done = _run_task(creature, env)
    assert (done.returncode, done.stdout.strip()) == (0, "SCRIPTED REPLY"), done.stderr
    assert asked == []

    del env[SCRIPT_ENV]
    assert _run_task(creature, env).returncode == 1
    assert asked, "the control never reached the provider"


def _chat(base: str, creature, tmp_path) -> str:
    """Wait for the server, start the creature and return its reply to one message."""
    with httpx.Client(base_url=base, timeout=60, trust_env=False) as client:
        deadline = time.monotonic() + 90
        while True:
            try:
                health = client.get("/healthz").json()
                break
            except httpx.HTTPError:
                assert time.monotonic() < deadline, "the server did not start"
                time.sleep(0.2)
        assert health == {"status": "ok", "model": "scripted"}
        made = client.post(
            "/api/sessions/active/agents",
            json={"config_path": str(creature), "pwd": str(tmp_path)},
        ).json()
        answer = client.post(
            f"/api/sessions/{made['session_id']}/creatures/{made['agent_id']}/chat",
            json={"message": "hello"},
        )
        return answer.json()["response"]


def test_the_server_child_of_the_app_uses_the_script(world, tmp_path):
    creature, env, asked = world
    port = _free_port()
    module = "kohakuterrarium.serving.desktop.server"
    command = [sys.executable, "-m", module, "--source", "--port", str(port)]
    command += ["--state-path", str(tmp_path / "desktop.json")]
    with open(tmp_path / "server.log", "w", encoding="utf-8") as log:
        process = subprocess.Popen(
            command, env=env, stdout=log, stderr=subprocess.STDOUT
        )
        try:
            answer = _chat(f"http://127.0.0.1:{port}", creature, tmp_path)
            assert answer == "SCRIPTED REPLY" and asked == []
        finally:
            process.kill()
            process.wait(30)
