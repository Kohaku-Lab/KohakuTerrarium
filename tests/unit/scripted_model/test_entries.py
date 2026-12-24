"""Every way to start KT answers from ``KT_TEST_LLM_SCRIPT`` and calls no provider.

Each entry runs as a real process whose creature names a provider on this
machine and has a key for it. That provider records what reaches it; the
control case shows it is reached when the variable is absent.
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


def _desktop(port, tmp_path):
    state = ["--state-path", str(tmp_path / "desktop.json")]
    module = "kohakuterrarium.serving.desktop.server"
    return [sys.executable, "-m", module, "--source", "--port", str(port), *state]


SERVERS = {
    "serve start -f": lambda port, _: [
        *KT, "serve", "start", "-f", "--dev", "--host", "127.0.0.1", "--port", str(port)
    ],
    "web": lambda port, _: [
        *KT, "web", "--dev", "--host", "127.0.0.1", "--port", str(port)
    ],
    "app's server child": _desktop,
    "api.main": lambda port, _: [
        sys.executable, "-m", "kohakuterrarium.api.main",
        "--host", "127.0.0.1", "--port", str(port),
    ],
}  # fmt: skip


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


@pytest.mark.parametrize("name", SERVERS)
def test_a_server_uses_the_script(world, tmp_path, name):
    creature, env, asked = world
    port = _free_port()
    log = open(tmp_path / "server.log", "w", encoding="utf-8")  # noqa: SIM115
    process = subprocess.Popen(
        SERVERS[name](port, tmp_path), env=env, stdout=log, stderr=subprocess.STDOUT
    )
    try:
        assert _chat(f"http://127.0.0.1:{port}", creature, tmp_path) == "SCRIPTED REPLY"
        assert asked == []
    finally:
        process.kill()
        process.wait(30)
        log.close()


def _serve(env, *args):
    return subprocess.run(
        [*KT, "serve", *args],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )


def test_a_background_server_inherits_the_script_and_a_real_one_is_refused(
    world, tmp_path
):
    creature, env, asked = world
    real = {k: v for k, v in env.items() if k != SCRIPT_ENV}
    port = str(_free_port())
    start = ("start", "--dev", "--host", "127.0.0.1", "--port", port)
    try:
        assert _serve(env, *start).returncode == 0
        assert _chat(f"http://127.0.0.1:{port}", creature, tmp_path) == "SCRIPTED REPLY"
        assert asked == []
        again = _serve(env, *start)
        assert again.returncode == 0 and "already running" in again.stdout
        assert _serve(env, "stop").returncode == 0

        assert _serve(real, *start).returncode == 0
        refused = _serve(env, *start)
        assert refused.returncode == 1
        assert "uses real models" in refused.stderr
    finally:
        _serve(real, "stop")
