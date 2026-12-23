import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "src"


def _loaded_modules(code: str) -> set[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC)
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    return set(json.loads(result.stdout))


def test_agent_startup_and_mcp_management_without_sdk():
    loaded = _loaded_modules(
        "import json, sys; sys.modules['mcp'] = None; "
        "from kohakuterrarium.core.agent import startup; "
        "from kohakuterrarium.cli.identity import mcp; "
        "from kohakuterrarium.mcp.client import MCPClientManager; "
        "assert MCPClientManager().list_servers() == []; "
        "print(json.dumps(sorted(sys.modules)))"
    )
    assert "kohakuterrarium.mcp.oauth" not in loaded


def test_cli_package_import_does_not_load_command_runtimes():
    loaded = _loaded_modules(
        "import json, sys; import kohakuterrarium.cli; "
        "print(json.dumps(sorted(sys.modules)))"
    )

    assert "kohakuterrarium.serving.web" not in loaded
    assert "kohakuterrarium.cli.run" not in loaded
    assert "kohakuterrarium.cli.admin.admin" not in loaded
    assert not any(name.startswith("fastapi") for name in loaded)
    assert not any(name.startswith("textual") for name in loaded)
    assert not any(name.startswith("prompt_toolkit") for name in loaded)


# What a command that only prints something has no use for.
HEAVY = (
    "PIL",
    "fastapi",
    "httpx",
    "kohakutui",
    "kohakuterrarium.core.agent",
    "kohakuterrarium.laboratory",
    "kohakuterrarium.studio.sessions",
    "kohakuterrarium.terrarium.engine.engine",
    "mcp",
    "numpy",
    "openai",
    "prompt_toolkit",
    "pydantic",
    "rich",
    "textual",
)


@pytest.mark.parametrize(
    "argv", [["--help"], ["--version"], ["list"], ["run", "--help"], ["mcp", "--help"]]
)
def test_a_short_command_loads_no_heavy_module(tmp_path, monkeypatch, argv):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    loaded = _loaded_modules(
        "import contextlib, io, json, sys; from kohakuterrarium import cli; "
        f"sys.argv = ['kt', *{argv!r}]; said = io.StringIO()"
        "\ntry:\n  with contextlib.redirect_stdout(said): cli.main()"
        "\nexcept SystemExit: pass"
        "\nassert said.getvalue(); print(json.dumps(sorted(sys.modules)))"
    )
    found = [
        name
        for name in loaded
        if any(name == heavy or name.startswith(f"{heavy}.") for heavy in HEAVY)
    ]
    assert found == []


def test_the_packaged_app_opened_by_its_icon_shows_its_window():
    loaded = _loaded_modules(
        "import json, sys; import kohakuterrarium.serving.desktop.desktop as desktop; "
        "opened = []; desktop.launch_desktop_app = lambda **kwargs: opened.append(1); "
        "from kohakuterrarium import cli; sys.argv = ['kt']; sys.stdin = None; "
        "cli.executable_is_stub = lambda: True; cli.main(); assert opened; "
        "print(json.dumps(sorted(sys.modules)))"
    )

    assert "kohakuterrarium.serving.web" not in loaded
    assert "kohakuterrarium.api.app" not in loaded
    assert not any(name.startswith("fastapi") for name in loaded)
    assert not any(name.startswith("uvicorn") for name in loaded)


def test_web_help_does_not_load_terminal_surfaces():
    loaded = _loaded_modules(
        "import contextlib, io, json, sys; from kohakuterrarium import cli; "
        "sys.argv = ['kt', 'web', '--help']; "
        "\ntry:\n  with contextlib.redirect_stdout(io.StringIO()): cli.main()"
        "\nexcept SystemExit: pass\nprint(json.dumps(sorted(sys.modules)))"
    )

    assert "kohakuterrarium.terrarium.engine.cli.tui" not in loaded
    assert "kohakuterrarium.terrarium.engine.cli.rich" not in loaded
    assert not any(name.startswith("textual") for name in loaded)
    assert not any(name.startswith("prompt_toolkit") for name in loaded)


def test_standalone_cli_import_does_not_load_tui_or_web():
    loaded = _loaded_modules(
        "import json, sys; import kohakuterrarium.cli.entry.cli; "
        "print(json.dumps(sorted(sys.modules)))"
    )

    assert "kohakuterrarium.terrarium.engine.cli.tui" not in loaded
    assert "kohakuterrarium.serving.web" not in loaded
    assert not any(name.startswith("textual") for name in loaded)


def test_standalone_tui_import_does_not_load_rich_cli_or_web():
    loaded = _loaded_modules(
        "import json, sys; import kohakuterrarium.cli.entry.tui; "
        "print(json.dumps(sorted(sys.modules)))"
    )

    assert "kohakuterrarium.terrarium.engine.cli.rich" not in loaded
    assert "kohakuterrarium.serving.web" not in loaded
    assert not any(name.startswith("prompt_toolkit") for name in loaded)
