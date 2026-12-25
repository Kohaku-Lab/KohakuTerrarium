"""Integration suite for ``serving/desktop/stay``.

One workflow: the server of ``kt app``, a real process, and the windows that come and go.
A window is a process that only waits. The model is scripted by ``KT_TEST_LLM_SCRIPT``.
"""

import json
import os
import subprocess
import sys
import time

import httpx
import pytest

from kohakuterrarium.hosting.desktop_launch import LAUNCH_ENV
from kohakuterrarium.serving.desktop.stay import window
from kohakuterrarium.serving.desktop.stay.record import new_record, read_record

pytestmark = pytest.mark.timeout(240)

CREATURE = """\
name: worker
system_prompt: You work.
input: {type: none}
output: {type: none}
"""


def _until(check, seconds=60):
    end = time.monotonic() + seconds
    while not (found := check()):
        assert time.monotonic() < end, "it does not happen"
        time.sleep(0.05)
    return found


class _Window:
    """A shell process with the server it started or joined."""

    def __init__(self):
        self.process = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(600)"]
        )

    def crash(self):
        self.process.kill()
        self.process.wait()


def _page(port, token):
    client = httpx.Client(
        base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=60
    )
    entered = client.get(f"/?kt_launch={token}")
    return client, entered.status_code


class TestAppStaysIntegration:
    @pytest.mark.parametrize("node", ["same", "separate"])
    def test_a_gem_keeps_the_app_while_windows_come_and_go(
        self, tmp_path, monkeypatch, node
    ):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "kt"))
        monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
        monkeypatch.setenv("KT_SECRET_STORE", "file")
        monkeypatch.setenv("KT_NODE_PROCESS", node)
        script = tmp_path / "script.json"
        script.write_text(json.dumps({"script": ["fine"]}), encoding="utf-8")
        monkeypatch.setenv("KT_TEST_LLM_SCRIPT", str(script))
        monkeypatch.chdir(tmp_path)
        (tmp_path / "worker").mkdir()
        creature = tmp_path / "worker" / "config.yaml"
        creature.write_text(CREATURE, encoding="utf-8")

        first = _Window()
        path = new_record()
        command = [
            *(sys.executable, "-m", "kohakuterrarium.serving.desktop.server"),
            *("--source", "--stays", "--port", "0", "--state-path", str(path)),
            *("--parent-pid", str(first.process.pid)),
        ]
        log_path = tmp_path / "server.log"
        log = log_path.open("w", encoding="utf-8")
        env = {**os.environ, LAUNCH_ENV: "launch"}
        server = subprocess.Popen(command, env=env, stdout=log, stderr=log)
        try:
            _until(lambda: read_record(path).get("status") == "ready")
            page, code = _page(read_record(path)["port"], "launch")
            # Without staged assets the page itself is missing; the door is what counts.
            assert code == 302
            body = {"name": "Ruby", "creature": str(tmp_path / "worker")}
            assert page.post("/api/gems", json=body).status_code == 200

            # The window crashes: the Gem lives on, and the old cookie opens nothing.
            first.crash()
            waiting = _until(
                lambda: (r := read_record(path)).get("status") == "waiting" and r
            )
            assert server.poll() is None and "token" not in waiting
            assert page.get("/api/gems").status_code == 401
            assert _page(waiting["port"], "launch")[1] == 401

            # The next window finds it, with a token that works for it alone.
            process, found, answer = window.join_server()
            assert found == path and answer["port"] == waiting["port"]
            page, code = _page(answer["port"], answer["token"])
            assert code == 302
            assert _page(answer["port"], answer["token"])[1] == 401
            assert [gem["name"] for gem in page.get("/api/gems").json()] == ["Ruby"]

            # It closes in order, and the one after it takes the last Gem away.
            assert window.leave_server(process, path, 10.0)
            process, _, answer = window.join_server()
            page, code = _page(answer["port"], answer["token"])
            assert code == 302
            assert page.delete("/api/gems/ruby").status_code == 200
            assert not window.leave_server(process, path, 10.0)
            assert server.wait(30) == 0 and not path.exists()
            assert window.quit_waiting() == (0, 0)
            log.flush()
            text = log_path.read_text(encoding="utf-8")
            assert "goes on" in text and answer["token"] not in text
        finally:
            first.crash()
            if server.poll() is None:
                server.kill()
            server.wait()
            log.close()
