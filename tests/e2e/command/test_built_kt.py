"""E2E journey: the ``kt`` of a package that was built and installed, with its own Python.

Nothing of the source under test and nothing scripted is in its processes: the model is a
server on this computer. ``KT_TEST_BUILT_KT`` names the program; without it this skips.
"""

import json
import os
import platform
import sys
from pathlib import Path

import pytest

from tests.e2e._kt import Kt
from tests.helpers.models.fake_model_server import Answer, fake_model_server
from tests.helpers.waiting import wait_until_sync

BUILT = "KT_TEST_BUILT_KT"
pytestmark = [
    pytest.mark.timeout(300),
    pytest.mark.skipif(not os.environ.get(BUILT), reason=f"{BUILT} names no program"),
]


@pytest.fixture
def kt(tmp_path):
    one = Kt(tmp_path / "home", None, program=Path(os.environ[BUILT]))
    yield one
    one.power_off()


def _sent(model) -> str:
    """All that the model was sent."""
    return json.dumps(model.chats, ensure_ascii=False)


def test_a_built_kt_serves_works_and_runs_a_task(kt):
    """kt web → its page → a model → a creature runs a command on this machine and says
    what it saw → the server ends with all it began → kt run gives the same creature a
    task → the sessions of both are there."""
    clerk = kt.home / "creatures" / "clerk"
    clerk.mkdir(parents=True)
    config = {
        "name": "clerk",
        "system_prompt": "You help.",
        "tools": ["bash", "python"],
    }
    (clerk / "config.yaml").write_text(json.dumps(config), encoding="utf-8")
    provider = {"name": "acme", "backend_type": "openai"}
    profile = {"name": "think", "model": "acme-think", "provider": "acme"}

    with fake_model_server() as model:
        with kt.web() as server:
            page = server.http.get("/")
            assert page.is_success and "<script" in page.text
            url = {"base_url": model.base_url}
            server.post("/api/settings/backends", provider | url)
            server.post("/api/settings/keys", {"provider": "acme", "key": "k"})
            server.post("/api/settings/profiles", {**profile, "max_context": 128000})
            assert kt.run("model", "default", "acme/think").returncode == 0
            made = server.post(
                "/api/sessions/active/agents",
                {"config_path": str(clerk), "pwd": str(kt.work), "name": "ann"},
            )
            code = (
                "import platform, sys; print(platform.machine(), sys.version_info[0])"
            )
            model.script.append(
                Answer(call=("bash", {"command": "echo $((6 * 7)) lamps"}))
            )
            model.script.append(Answer(call=("python", {"code": code})))
            model.script.append(Answer(text="Lamps are counted."))
            at = f"/api/sessions/{made['session_id']}/creatures/{made['agent_id']}/chat"
            server.post(at, {"message": "Count the lamps."})
            assert "42 lamps" in _sent(model)
            assert f"{platform.machine()} {sys.version_info[0]}" in _sent(model)
            server.process.terminate()
            server.process.wait(60)
        wait_until_sync(lambda: not kt.runs(), what="all of the server to end")

        model.reply = "The door is ultramarine."
        done = kt.run("run", str(clerk), "--task", "What colour is the door?")
        assert done.returncode == 0, done.stderr
        assert "The door is ultramarine." in done.stdout
    assert len(kt.sessions(".kohakutr")) == 2
