import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "src"


def _loaded_modules(code: str, *args: str) -> set[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC)
    result = subprocess.run(
        [sys.executable, "-c", code, *args],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    return set(json.loads(result.stdout.splitlines()[-1]))


def test_web_and_desktop_modules_import_without_the_application():
    loaded = _loaded_modules("""
import json, sys
import kohakuterrarium.serving.desktop.desktop
assert not {"fastapi", "uvicorn", "kohakuterrarium.serving.web"} & set(sys.modules)
import kohakuterrarium.serving.web
print(json.dumps(sorted(sys.modules)))
""")
    assert "kohakuterrarium.api.app" not in loaded
    assert "kohakuterrarium.terrarium.engine.engine" not in loaded
    assert "kohakuterrarium.llm.anthropic.provider" not in loaded
    assert "kohakuterrarium.builtins.tools.web.fetch" not in loaded


# What a server needs only once somebody uses it.
HEAVY_AT_START = (
    "PIL",
    "aiofiles",
    "anthropic",
    "ddgs",
    "httpx",
    "libcst",
    "mcp",
    "openai",
    "packaging",
    "playwright",
    "ruamel",
    "segno",
    "truststore",
    "websockets.asyncio.server",
    "kohakuterrarium.api.remote_access.ways.all",
    "kohakuterrarium.browser",
    "kohakuterrarium.builtins.command_words",
    "kohakuterrarium.builtins.tools.web",
    "kohakuterrarium.builtins.user_commands",
    "kohakuterrarium.hosting.installs.shims",
    "kohakuterrarium.computer",
    "kohakuterrarium.launcher.feeds",
    "kohakuterrarium.launcher.update_runner",
    "kohakuterrarium.link.client",
    "kohakuterrarium.hosting.at_login",
    "kohakuterrarium.llm.anthropic.provider",
    "kohakuterrarium.llm.demo.provider",
    "kohakuterrarium.llm.openai.provider",
    "kohakuterrarium.session.search.index",
    "kohakuterrarium.studio.gems.host",
    "kohakuterrarium.studio.gems.record",
    "kohakuterrarium.studio.manage.know",
    "kohakuterrarium.studio.setup.flow",
    "kohakuterrarium.studio.symbionts.host",
    "kohakuterrarium.studio.symbionts.record",
)
# What a creature needs only once one of its tools runs or its model is asked.
HEAVY_AT_A_CREATURE = (
    "PIL",
    "aiofiles",
    "anthropic",
    "ddgs",
    "html2text",
    "httpx",
    "libcst",
    "mcp",
    "openai",
    "playwright",
    "kohakuterrarium.browser.network.proxy",
    "kohakuterrarium.browser.session.assembly",
    "kohakuterrarium.computer.android",
    "kohakuterrarium.computer.desks",
    "kohakuterrarium.computer.session.session",
)
# A module more is no failure; hundreds more are a slower start for everyone. Python's
# own are not counted: each version of it has others.
MOST_MODULES_AT_START = 2500

START = """
import asyncio, gc, json, sys
before = sys.getswitchinterval(), gc.get_threshold()
from kohakuterrarium.api.app import create_app
# A program that uses KT as a library keeps its own settings.
assert before == (sys.getswitchinterval(), gc.get_threshold())

async def start():
    app = create_app()
    async with app.router.lifespan_context(app):
        await asyncio.sleep(0.2)
        print(json.dumps(sorted(sys.modules)))

asyncio.run(start())
"""
CREATURE = """
import asyncio, json, sys
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.testing.llm import ScriptedLLM

async def start():
    agent = await Agent.build(sys.argv[1], llm=ScriptedLLM(["done"]), io="headless")
    await agent.start()
    print(json.dumps(sorted(sys.modules)))
    await agent.stop()

asyncio.run(start())
"""
TOOLS = "read write edit multi_edit glob grep tree bash web_fetch web_search ask"


def _those_of(heavy: tuple[str, ...], loaded: set[str]) -> list[str]:
    return [
        name for name in heavy if any(f"{m}.".startswith(f"{name}.") for m in loaded)
    ]


def test_a_server_starts_without_what_nobody_used_yet(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    loaded = _loaded_modules(START)
    assert "kohakuterrarium.terrarium.engine.engine" in loaded
    assert _those_of(HEAVY_AT_START, loaded) == []
    ours = [m for m in loaded if m.split(".")[0] not in sys.stdlib_module_names]
    assert len(ours) < MOST_MODULES_AT_START


def test_a_creature_starts_without_what_its_tools_need(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "home"))
    config = {
        "name": "typist",
        "system_prompt": "offline",
        "tools": [{"name": name} for name in TOOLS.split()],
    }
    (tmp_path / "config.json").write_text(json.dumps(config), encoding="utf-8")
    loaded = _loaded_modules(CREATURE, str(tmp_path))
    assert "kohakuterrarium.builtins.tools.web.fetch" in loaded
    assert "kohakuterrarium.builtins.plugins.browser.plugin" in loaded
    assert "kohakuterrarium.builtins.plugins.computer.plugin" in loaded
    assert _those_of(HEAVY_AT_A_CREATURE, loaded) == []
