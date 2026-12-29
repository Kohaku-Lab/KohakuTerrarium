"""What a command loads before it says something: the start of ``kt`` stays quick."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[3] / "src"

# What a command that only prints something has no use for.
HEAVY = """PIL fastapi httpx kohakutui kohakuterrarium.core.agent
kohakuterrarium.laboratory kohakuterrarium.studio.sessions
kohakuterrarium.terrarium.engine.engine kohakuterrarium.serving.web mcp numpy openai
prompt_toolkit pydantic rich textual uvicorn""".split()

SHORT = """--help
--version
config backend list
config key list
config llm list
config login --help
config mcp list
config show
extension list
history --help
list
mcp --help
model list
model show no-such-model
resume --help
resume no-such-session
run --help
triage --help
web --help"""


def _prints(code: str):
    env = os.environ.copy()
    others = env.get("PYTHONPATH")
    env["PYTHONPATH"] = os.pathsep.join([str(SRC), *([others] if others else [])])
    done = subprocess.run(
        [sys.executable, "-c", code], env=env, capture_output=True, text=True
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def _loaded(code: str, names: list[str]) -> list[str]:
    """Which of ``names`` are loaded, or something below them, after ``code``."""
    code = f"import json, sys; {code}; print(json.dumps(sorted(sys.modules)))"
    return [
        module
        for module in _prints(code)
        if any(f"{module}.".startswith(f"{name}.") for name in names)
    ]


def test_a_short_command_loads_nothing_heavy():
    """One after the other in one process: the first that loads something is named."""
    run = f"""
import contextlib, io, json, sys
from kohakuterrarium import cli
heavy, found = {HEAVY!r}, {{}}
for line in {SHORT.splitlines()!r}:
    before = set(sys.modules)
    sys.argv, said = ["kt", *line.split()], io.StringIO()
    try:
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            cli.main()
    except SystemExit:
        pass
    assert said.getvalue(), line
    new = set(sys.modules) - before
    if bad := [m for m in new if any(f"{{m}}.".startswith(f"{{h}}.") for h in heavy)]:
        found[line] = sorted(bad)[:5]
print(json.dumps(found))
"""
    assert _prints(run) == {}


CLI = "kohakuterrarium.cli"
SURFACES = "kohakuterrarium.terminal.launch"


@pytest.mark.parametrize(
    ("module", "unwanted"),
    [
        (CLI, [f"{CLI}.run", f"{CLI}.admin.admin", *HEAVY]),
        # The engine comes once the session is known.
        (f"{CLI}.resume", HEAVY),
        (f"{CLI}.run", [f"{SURFACES}.rich", f"{SURFACES}.tui", *HEAVY]),
        (f"{CLI}.entry.cli", [f"{SURFACES}.tui", "textual", "fastapi"]),
        (f"{CLI}.entry.tui", [f"{SURFACES}.rich", "prompt_toolkit", "fastapi"]),
        (f"{SURFACES}.rich", [f"{SURFACES}.tui", "textual"]),
    ],
)
def test_a_part_of_the_command_line_leaves_the_others_out(module, unwanted):
    assert _loaded(f"import {module}", unwanted) == []


def test_kt_works_without_the_mcp_package():
    code = (
        "sys.modules['mcp'] = None; "
        "from kohakuterrarium.core.agent import startup; "
        "from kohakuterrarium.cli.identity import mcp; "
        "from kohakuterrarium.mcp.client import MCPClientManager; "
        "assert MCPClientManager().list_servers() == []"
    )
    assert _loaded(code, ["kohakuterrarium.mcp.oauth"]) == []


def test_a_terminal_surface_opens_without_the_http_client_and_pydantic():
    pytest.importorskip("kohakutui")
    code = (
        "import kohakuterrarium.terminal.ktui.shell.shell; "
        "import kohakuterrarium.session.resume.images; "
        "assert 'kohakuterrarium.core.agent' in sys.modules"
    )
    sign_in = "kohakuterrarium.llm.sign_in.callback"
    unwanted = ["httpx", "openai", "pydantic", "ruamel.yaml", sign_in]
    assert _loaded(code, unwanted) == []


def test_the_packaged_app_opened_by_its_icon_shows_its_window():
    ships_pywebview = (
        "import types; from importlib.machinery import ModuleSpec; "
        "sys.modules['webview'] = types.ModuleType('webview'); "
        "sys.modules['webview'].__spec__ = ModuleSpec('webview', None); "
    )
    code = ships_pywebview + (
        "import kohakuterrarium.serving.desktop.desktop as desktop; "
        "opened = []; desktop.launch_desktop_app = lambda **kwargs: opened.append(1); "
        "from kohakuterrarium import cli; sys.argv = ['kt']; sys.stdin = None; "
        "cli.executable_is_stub = lambda: True; cli.main(); assert opened"
    )
    server = ["kohakuterrarium.serving.web", "kohakuterrarium.api.app"]
    assert _loaded(code, [*server, "fastapi", "uvicorn"]) == []
