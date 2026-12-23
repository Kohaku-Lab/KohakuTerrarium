"""``KT_TEST_LLM_SCRIPT`` covers every place that can build a model."""

import ast
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from kohakuterrarium.api.routes.health import healthz
from kohakuterrarium.cli import serve_on_demand
from kohakuterrarium.llm import scripted_server
from kohakuterrarium.llm.profiles import backend_registry
from kohakuterrarium.llm.scripted_model import SCRIPT_ENV, scripted_factory
from kohakuterrarium.testing.llm_seam import LLM_FACTORY_TARGETS

SRC = Path(__file__).resolve().parents[3] / "src" / "kohakuterrarium"
FACTORIES = {attr for _, attr in LLM_FACTORY_TARGETS}
URL = "http://127.0.0.1:1"

# Every console script and ``python -m`` module that can lead to a model.
ENTRIES = [
    "kohakuterrarium.__main__",
    "kohakuterrarium.cli",
    "kohakuterrarium.cli.entry.cli",
    "kohakuterrarium.cli.entry.tui",
    "kohakuterrarium.cli.entry.ui",
    "kohakuterrarium.cli.lab_client",
    "kohakuterrarium.cli.run",
    "kohakuterrarium.serving.desktop.desktop",
    "kohakuterrarium.serving.desktop.server",
    "kohakuterrarium.serving.mcp",
    "kohakuterrarium.compose",
]

PROBE = """
import importlib, sys
from kohakuterrarium.testing.llm_seam import LLM_FACTORY_TARGETS
for name in sys.argv[1].split(","):
    importlib.import_module(name)
for module, attr in LLM_FACTORY_TARGETS:
    llm = getattr(importlib.import_module(module), attr)()
    assert llm.script[0].response == "SCRIPTED", (module, attr)
from kohakuterrarium.llm.anthropic.provider import AnthropicProvider
from kohakuterrarium.llm.codex.provider import CodexOAuthProvider
from kohakuterrarium.llm.openai.provider import OpenAIProvider
for build in (
    lambda: OpenAIProvider(api_key="fake", model="m"),
    lambda: AnthropicProvider(api_key="fake", model="m"),
    lambda: CodexOAuthProvider(model="m"),
):
    try:
        build()
    except RuntimeError as exc:
        assert "KT_TEST_LLM_SCRIPT" in str(exc)
    else:
        raise SystemExit("a real provider was built")
print("ALL SCRIPTED")
"""


def _python(tmp_path, *args, **env):
    return subprocess.run(
        [sys.executable, "-c", *args],
        env={**_env(tmp_path), **env},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )


def _env(tmp_path) -> dict[str, str]:
    clean = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}
    clean.pop(SCRIPT_ENV, None)
    return {
        **clean,
        "KT_CONFIG_DIR": str(tmp_path / "kt"),
        "OPENROUTER_API_KEY": "fake-key",
    }


@pytest.fixture
def script(tmp_path):
    path = tmp_path / "script.json"
    path.write_text(json.dumps({"script": ["SCRIPTED"]}), encoding="utf-8")
    return path


@pytest.mark.parametrize("entry", ENTRIES)
def test_every_factory_is_scripted_whatever_was_imported_first(tmp_path, script, entry):
    run = _python(tmp_path, PROBE, entry, **{SCRIPT_ENV: str(script)})
    assert "ALL SCRIPTED" in run.stdout, run.stderr[-3000:]


def test_without_the_variable_nothing_of_the_testing_package_is_imported(tmp_path):
    code = (
        "import sys, importlib\n"
        "for n in sys.argv[1].split(','): importlib.import_module(n)\n"
        "import kohakuterrarium.api.app, kohakuterrarium.validate\n"
        "print([m for m in sys.modules if 'kohakuterrarium.testing' in m])"
    )
    run = _python(tmp_path, code, ",".join(ENTRIES))
    assert run.stdout.splitlines()[-1:] == ["[]"], run.stdout + run.stderr[-3000:]


@pytest.mark.parametrize("content", [None, "{", '{"script": 1}'])
def test_an_unusable_script_ends_the_process(tmp_path, content):
    path = tmp_path / "bad.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    run = _python(
        tmp_path,
        "import kohakuterrarium.validate; print('WENT ON')",
        **{SCRIPT_ENV: str(path)},
    )
    assert run.returncode == 1
    assert "WENT ON" not in run.stdout
    assert f"{SCRIPT_ENV} is set, but the scripted model cannot be used" in run.stderr


def test_a_missing_testing_package_ends_the_process(monkeypatch, script):
    monkeypatch.setenv(SCRIPT_ENV, str(script))
    monkeypatch.setitem(sys.modules, "kohakuterrarium.testing.subprocess_seam", None)
    with pytest.raises(SystemExit, match="cannot be used"):
        scripted_factory()


def _calls_and_imports():
    for path in SRC.rglob("*.py"):
        name = ".".join(
            ("kohakuterrarium", *path.relative_to(SRC).with_suffix("").parts)
        )
        yield name, ast.parse(path.read_text(encoding="utf-8"))


def test_models_are_built_only_behind_the_factories():
    """A new builder or a new importer of a factory must join the switch."""
    builders, importers = set(), set()
    for module, tree in _calls_and_imports():
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = getattr(node.func, "id", getattr(node.func, "attr", ""))
                if name.endswith("Provider") and name[0].isupper():
                    builders.add(module)
            if (
                isinstance(node, ast.ImportFrom)
                and node.module == "kohakuterrarium.bootstrap.llm"
            ):
                importers |= {
                    (module, a.name) for a in node.names if a.name in FACTORIES
                }
    own_forks = {m for m in builders if m.startswith("kohakuterrarium.llm.")}
    # ``agent_init`` and ``agent.model`` make only the placeholder without a model.
    assert builders - own_forks == {
        "kohakuterrarium.bootstrap.llm",
        "kohakuterrarium.bootstrap.agent_init",
        "kohakuterrarium.core.agent.model",
    }
    behind = {t for t in LLM_FACTORY_TARGETS if t[0] != "kohakuterrarium.bootstrap.llm"}
    assert importers == behind


def test_no_external_agent_is_bound_while_models_are_scripted(monkeypatch):
    bound = backend_registry.PackageBackendDescriptor(
        name="ext", module="", class_name="", package="p", creature_class="m:C"
    )
    monkeypatch.setattr(backend_registry, "package_backend", lambda name: bound)
    monkeypatch.setattr(backend_registry, "_scan", lambda: ({"ext": bound}, []))
    monkeypatch.delenv(SCRIPT_ENV, raising=False)
    assert backend_registry.bound_backend("ext") is bound
    assert backend_registry.any_bound_backend()
    monkeypatch.setenv(SCRIPT_ENV, "script.json")
    assert backend_registry.bound_backend("ext") is None
    assert not backend_registry.any_bound_backend()


class TestRunningServer:
    """A server started without the variable is refused, not used."""

    @pytest.fixture
    def answer(self, monkeypatch):
        def set_answer(value):
            def get(url, **_):
                assert url == f"{URL}/healthz"
                if isinstance(value, Exception):
                    raise value
                return httpx.Response(200, **value)

            monkeypatch.setattr(scripted_server.httpx, "get", get)

        return set_answer

    @pytest.mark.parametrize(
        "value", [{"json": {"status": "ok"}}, {"text": "<html>"}, {"json": []}]
    )
    def test_a_server_with_real_models_ends_the_command(
        self, monkeypatch, answer, value
    ):
        monkeypatch.setenv(SCRIPT_ENV, "script.json")
        answer(value)
        with pytest.raises(SystemExit, match="uses real models"):
            scripted_server.require_scripted_server(URL)

    def test_attach_does_not_use_it(self, monkeypatch, answer):
        pytest.importorskip("kohakutui")
        ktui_remote = importlib.import_module(
            "kohakuterrarium.terrarium.engine.cli.ktui_remote"
        )
        monkeypatch.setenv(SCRIPT_ENV, "script.json")
        monkeypatch.setattr(ktui_remote, "ktui_unavailable", lambda: "")
        answer({"json": {"status": "ok"}})
        with pytest.raises(SystemExit, match="uses real models"):
            ktui_remote.attach_cli("session", URL)

    def test_the_background_server_does_not_use_it(self, monkeypatch, tmp_path, answer):
        monkeypatch.setenv(SCRIPT_ENV, "script.json")
        monkeypatch.setenv("KT_SERVER_RUN_DIR", str(tmp_path / "run"))
        runtime = {"alive": True, "state": {"url": "http://0.0.0.0:1"}}
        monkeypatch.setattr(serve_on_demand, "_current_runtime", lambda: runtime)
        answer({"json": {"status": "ok"}})
        with pytest.raises(SystemExit, match="uses real models"):
            serve_on_demand.ensure_server()

    def test_a_scripted_or_absent_server_passes(self, monkeypatch, answer):
        monkeypatch.setenv(SCRIPT_ENV, "script.json")
        answer({"json": {"status": "ok", "model": "scripted"}})
        scripted_server.require_scripted_server(URL)
        answer(httpx.ConnectError("no server"))
        scripted_server.require_scripted_server(URL)

    def test_a_server_too_busy_to_say_ends_the_command(self, monkeypatch, answer):
        monkeypatch.setenv(SCRIPT_ENV, "script.json")
        answer(httpx.ReadTimeout("busy"))
        with pytest.raises(SystemExit, match="did not say"):
            scripted_server.require_scripted_server(URL)

    def test_without_the_variable_no_server_is_asked(self, monkeypatch, answer):
        monkeypatch.delenv(SCRIPT_ENV, raising=False)
        answer(AssertionError("asked"))
        scripted_server.require_scripted_server(URL)

    async def test_a_server_says_which_models_it_has(self, monkeypatch):
        monkeypatch.delenv(SCRIPT_ENV, raising=False)
        assert await healthz() == {"status": "ok"}
        monkeypatch.setenv(SCRIPT_ENV, "script.json")
        assert await healthz() == {"status": "ok", "model": "scripted"}
