"""An update of a package reaches creatures that run, without anybody restarting KT."""

import importlib.util
import json
import os
import re
import socket
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api import deps, new_code
from kohakuterrarium.api.app import create_app
from kohakuterrarium.packages.in_use import forget_code
from kohakuterrarium.packages.install import install_package, update_package
from kohakuterrarium.packages.locations import packages_dir
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.testing.llm_seam import install_llm_seam
from kohakuterrarium.testing.subprocess_seam import scripted_factory
from tests.helpers.packages.git_tree import Tree
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(130)

FERN = "creatures/fern/config.yaml"
MONDAY = 1_790_000_000
MANIFEST = """name: {name}
version: 1.0.0
creatures: [{{name: fern}}]
tools: [{{name: water, module: {name}_kit.water, class: water}}]
"""
CREATURE = """name: fern
system_prompt: You water.
tools: [{name: water, type: package}]
input: {type: none}
output: {type: none}
"""
WATER = """from kohakuterrarium import tool
from {name}_kit.amount import ML

@tool
async def water(plant: str) -> str:
    "Water a plant."
    return f"{{plant}} has {{ML}} ml"
"""


class _Package:
    """The package of somebody else, whose tool tells ``amount``."""

    def __init__(self, folder: Path, name: str, amount: int) -> None:
        self.name = name
        self.tree = Tree(folder / name)
        self.tree.write("kohaku.yaml", MANIFEST.format(name=name))
        self.tree.write(FERN, CREATURE)
        self.tree.write(f"{name}_kit/__init__.py", "")
        self.tree.write(f"{name}_kit/water.py", WATER.format(name=name))
        self.publish(amount)

    def publish(self, amount: int) -> None:
        self.tree.write(f"{self.name}_kit/amount.py", f"ML = {amount}\n")
        self.tree.commit()


class _Server:
    """What a user asks of a server with one creature."""

    def __init__(self, client: TestClient) -> None:
        self.client = client

    def ask(self, method: str, path: str, **body) -> dict:
        answer = self.client.request(method, f"/api{path}", json=body or None)
        assert answer.status_code == 200, answer.text
        return answer.json()

    def begin(self, config: str, folder: Path) -> None:
        body = {"config_path": config, "pwd": str(folder)}
        made = self.ask("POST", "/sessions/active/creature", **body)
        cid = made["creatures"][0]["creature_id"]
        self.session = f"/api/sessions/active/{made['session_id']}"
        self.creature = f"/sessions/{made['session_id']}/creatures/{cid}"

    def waters(self) -> str:
        """What the tool said in the turn that is made now."""
        self.ask("POST", f"{self.creature}/chat", message="water it")
        history = json.dumps(self.ask("GET", f"{self.creature}/history"))
        return re.findall(r"fern has (\d+) ml", history)[-1]

    def uses(self, amount: int) -> bool:
        """Whether the creatures are back, with that version of the tool."""
        is_back = self.client.get(self.session).status_code == 200
        return is_back and self.waters() == str(amount)

    def old_code(self) -> dict | None:
        return self.ask("GET", "/node").get("old_code")

    def losses(self) -> set[str]:
        return {one["kind"] for one in self.ask("GET", "/node/losses")}


@pytest.fixture(params=["separate", "same"])
def server(request, tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    monkeypatch.setenv("KT_NODE_PROCESS", request.param)
    script = tmp_path / "script.json"
    calls = [["water", {"plant": "fern"}]]
    turn = [{"match": "water it", "response": "", "calls": calls}, "Done."]
    script.write_text(json.dumps({"script": turn * 9}), encoding="utf-8")
    monkeypatch.setenv("KT_TEST_LLM_SCRIPT", str(script))
    install_llm_seam(monkeypatch, scripted_factory(str(script)))
    monkeypatch.setattr(new_code, "LOOK_SECONDS", 0.2)
    deps.set_service(None)
    with TestClient(create_app()) as client:
        server = _Server(client)
        server.name = f"plants_{request.param}"
        yield server
    deps.set_service(None)
    close_session_index()
    forget_code()


def test_the_new_code_comes_into_use_by_itself(server, tmp_path):
    """Fault: an updated package keeps its old code in memory for as long as KT runs, or
    a restart by itself takes the open terminal of the user away."""
    plants = _Package(tmp_path, server.name, 100)
    server.ask("POST", "/registry/install", url=plants.tree.root.as_uri())
    server.begin(f"@{plants.name}/creatures/fern", tmp_path)
    assert server.waters() == "100"
    assert server.losses() == set() and server.old_code() is None

    with ExitStack() as open_things:
        pty = f"/ws{server.creature}/pty"
        open_things.enter_context(server.client.websocket_connect(pty))
        wait_until_sync(lambda: server.losses() == {"terminal"}, timeout=30)
        plants.publish(200)
        server.ask("POST", f"/registry/{plants.name}/update")
        waits = wait_until_sync(server.old_code, timeout=30)
        assert waits["packages"] == [plants.name]
        assert {one["kind"] for one in waits["losses"]} == {"terminal"}
        assert server.waters() == "100"

        # Another update, by a command beside the server: one restart brings both.
        plants.publish(300)
        update_package(plants.name)
        assert server.waters() == "100"
    wait_until_sync(lambda: server.old_code() is None, timeout=60)
    wait_until_sync(lambda: server.uses(300), timeout=60, interval=0.5)

    # Who does not want to wait presses the button.
    with server.client.websocket_connect(f"/ws{server.creature}/pty"):
        line = "ping -n 300 127.0.0.1" if os.name == "nt" else "sleep 300"
        body = {"id": uuid.uuid4().hex, "line": line}
        server.ask("POST", f"{server.creature}/shell-lines", **body)
        wait_until_sync(lambda: server.losses() == {"terminal", "line"}, timeout=30)
        plants.publish(400)
        server.ask("POST", f"/registry/{plants.name}/update")
        wait_until_sync(server.old_code, timeout=30)
        server.ask("POST", "/node/restart")
        wait_until_sync(lambda: server.old_code() is None, timeout=60)
        wait_until_sync(lambda: server.uses(400), timeout=60, interval=0.5)


def test_a_model_that_is_being_connected_is_waited_for(server, tmp_path):
    """Fault: the first screen installs the package of a program and tries its model,
    while KT takes the modules of packages out of its memory."""
    if not server.name.endswith("same"):
        pytest.skip("what is set up runs in the process of the server")
    plants = _Package(tmp_path, server.name, 100)
    server.ask("POST", "/registry/install", url=plants.tree.root.as_uri())
    server.begin(f"@{plants.name}/creatures/fern", tmp_path)
    assert server.waters() == "100"
    with socket.create_server(("127.0.0.1", 0)) as silent, ThreadPoolExecutor() as pool:
        url = f"http://127.0.0.1:{silent.getsockname()[1]}/v1"
        body = {"kind": "server", "base_url": url, "model": "m"}
        setup = pool.submit(server.client.post, "/api/setup/connect", json=body)
        asked, _ = silent.accept()
        plants.publish(200)
        server.ask("POST", f"/registry/{plants.name}/update")
        waits = wait_until_sync(server.old_code, timeout=30)
        assert {one["kind"] for one in waits["losses"]} == {"job"}
        assert server.waters() == "100"
        asked.close()
        silent.close()
        assert setup.result(timeout=60).status_code == 200
    wait_until_sync(lambda: server.old_code() is None, timeout=60)
    wait_until_sync(lambda: server.uses(200), timeout=60, interval=0.5)


def test_code_that_is_updated_within_a_second_is_the_new_one(tmp_path, monkeypatch):
    """Fault: Python runs what it compiled of the version before, for it knows a source by
    its size and the second it was written in."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setattr(sys, "dont_write_bytecode", False)
    plants = _Package(tmp_path, "plants_soon", 100)
    install_package(plants.tree.root.as_uri())
    source = packages_dir() / "plants_soon/plants_soon_kit/amount.py"

    def amount() -> int:
        os.utime(source, (MONDAY, MONDAY))
        spec = importlib.util.spec_from_file_location("plants_soon_amount", source)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.ML

    assert amount() == 100
    plants.publish(200)
    update_package("plants_soon")
    assert amount() == 200


def test_the_app_on_a_phone_leaves_it_to_its_user(server, tmp_path, monkeypatch):
    """Fault: the creatures of the app start again under the hands of its user."""
    if not server.name.endswith("same"):
        pytest.skip("there is no other process on a phone")
    monkeypatch.setattr(new_code, "can_separate", lambda: False)
    plants = _Package(tmp_path, server.name, 100)
    server.ask("POST", "/registry/install", url=plants.tree.root.as_uri())
    server.begin(f"@{plants.name}/creatures/fern", tmp_path)
    assert server.waters() == "100"
    plants.publish(200)
    server.ask("POST", f"/registry/{plants.name}/update")
    waits = wait_until_sync(server.old_code, timeout=30)
    assert waits["by_hand"] and waits["losses"] == []
    # More looks than those after which others start again.
    code = server.client.app.state.new_code
    for _ in range(3):
        server.client.portal.call(code.look)
    assert server.old_code() and server.waters() == "100"
    server.ask("POST", "/node/restart")
    wait_until_sync(lambda: server.uses(200), timeout=60, interval=0.5)
