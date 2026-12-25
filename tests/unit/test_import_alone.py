"""Packages of the server and its machines import first, before any other."""

import subprocess
import sys

IMPORTED_FIRST = (
    "kohakuterrarium.api.routes.machines.nodes",
    "kohakuterrarium.machines.answers",
    "kohakuterrarium.machines.answers.terrarium.files",
    "kohakuterrarium.laboratory.file_transfer",
    "kohakuterrarium.studio.deploy",
    "kohakuterrarium.studio.nodes",
    "kohakuterrarium.studio.sessions",
    "kohakuterrarium.studio.sessions.remote_terrarium",
    "kohakuterrarium.terrarium.multi_node.service",
)

# Each module starts with none of the framework loaded, in one interpreter.
PROBE = """
import importlib, sys
for name in sys.argv[1:]:
    for loaded in [m for m in sys.modules if m.split(".")[0] == "kohakuterrarium"]:
        del sys.modules[loaded]
    try:
        importlib.import_module(name)
    except ImportError as error:
        print(name, error)
"""


def _broken(*names: str) -> str:
    done = subprocess.run(
        [sys.executable, "-c", PROBE, *names],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
        check=True,
    )
    return done.stdout


def test_each_package_imports_before_the_others():
    assert _broken(*IMPORTED_FIRST) == ""


def test_the_probe_names_a_module_that_does_not_import():
    assert _broken("kohakuterrarium.no_such_module").startswith(
        "kohakuterrarium.no_such_module No module named"
    )
