"""E2E journey: a checkout of KT is pulled, and what it needs since then is not installed.

Every door is opened as a process of its own, on a Python that was given KT before the
pull: one library is missing first, and then only too old.
"""

import json
import os
import subprocess
import sys

import pytest

from tests.e2e._kt import SOURCE, Kt, free_port

pytestmark = pytest.mark.timeout(240)

LIBRARY = "karyo"
# Read by Python before anything else: another state of the libraries.
SITE = f"""
import importlib.metadata as metadata
import os
import sys

STATE = os.environ["TEST_LIBRARY"]


class Missing:
    def find_spec(self, name, path=None, target=None):
        if name.partition(".")[0] == "{LIBRARY}":
            raise ModuleNotFoundError(f"No module named {{name!r}}", name=name)


class Old(metadata.PathDistribution):
    version = "0.0.1"


def from_name(name, known=metadata.Distribution.from_name):
    if name != "{LIBRARY}":
        return known(name)
    if STATE == "missing":
        raise metadata.PackageNotFoundError(name)
    return Old(known(name)._path)


metadata.Distribution.from_name = from_name
if STATE == "missing":
    sys.meta_path.insert(0, Missing())
"""
BUILD = "import asyncio, kohakuterrarium as kt; asyncio.run(kt.Agent.build('a'))"


@pytest.fixture
def pulled(tmp_path) -> Kt:
    """KT that was installed from this checkout when it did not need the library yet."""
    kt = Kt(tmp_path / "home", [])
    site = tmp_path / "site-packages"
    note = site / "kohakuterrarium-0.0.1.dist-info"
    note.mkdir(parents=True)
    (note / "METADATA").write_text("Name: kohakuterrarium\nVersion: 0.0.1\n")
    source = {"url": SOURCE.parent.as_uri(), "dir_info": {"editable": True}}
    (note / "direct_url.json").write_text(json.dumps(source))
    os.utime(note / "direct_url.json", (0, 0))
    (site / "sitecustomize.py").write_text(SITE)
    creature = kt.work / "a"
    creature.mkdir()
    (creature / "config.yaml").write_text("name: a\nsystem_prompt: You help.\n")
    kt.env["PYTHONPATH"] = f"{site}{os.pathsep}{SOURCE}"
    return kt


def test_each_door_names_the_library_and_the_command(pulled):
    port = str(free_port())
    state = pulled.home / "server.json"
    server = ("--port", port, "--state-path", str(state))
    repairs = f'-e "{SOURCE.parent}"'

    def said(*words: str, module: str = "kohakuterrarium", ends: int = 1) -> str:
        """What the user reads of a door that ends with ``ends``."""
        done = subprocess.run(
            [sys.executable, *(("-m", module) if module else ()), *words],
            env=pulled.env,
            cwd=pulled.work,
            input="an order\n",
            capture_output=True,
            encoding="utf-8",
            timeout=120,
        )
        assert done.returncode == ends, f"{words}:\n{done.stdout}\n{done.stderr}"
        return done.stdout + done.stderr

    pulled.env["TEST_LIBRARY"] = "missing"
    for door in (
        ("run", "a", "--task", "x"),
        ("validate", "a"),
        ("web", "--dev", "--port", port),
        ("serve", "start", "--dev", "--port", port),
    ):
        text = said(*door)
        assert LIBRARY in text and "Traceback" not in text, f"{door}:\n{text}"
        # Said once, also where the process of the creatures cannot start either.
        assert text.count(repairs) == 1, f"{door}:\n{text}"
    assert repairs in said(module="kohakuterrarium.serving.node")
    said(*server, "--source", module="kohakuterrarium.serving.desktop.server")
    assert repairs in json.loads(state.read_text("utf-8"))["error"]
    assert repairs in said("-c", BUILD, module="").rpartition("InstallNotWhole")[2]

    pulled.env["TEST_LIBRARY"] = "old"
    text = said("validate", "a", ends=0)
    assert f"{LIBRARY} 0.0.1" in text and text.count(repairs) == 1
    text = said(
        "-c", "import kohakuterrarium as kt; kt.Agent, kt.Studio", module="", ends=0
    )
    assert f"{LIBRARY} 0.0.1" in text and text.count(repairs) == 1
