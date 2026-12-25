"""``KT_TEST_LLM_SCRIPT`` covers every place that can build a model."""

import ast
import importlib
import json
import os
import subprocess
import sys

import httpx
import pytest

from kohakuterrarium.api.routes.health import healthz
from kohakuterrarium.cli.commands import build_parser
from kohakuterrarium.cli.serve import on_demand as serve_on_demand
from kohakuterrarium.cli.serve import serve
from kohakuterrarium.llm import scripted_server
from kohakuterrarium.llm.profiles import backend_registry
from kohakuterrarium.llm.scripted_model import SCRIPT_ENV, scripted_factory
from kohakuterrarium.testing.llm import ScriptEntry
from kohakuterrarium.testing.llm_seam import LLM_FACTORY_TARGETS

from tests.helpers.source_tree import modules_naming

FACTORIES = {attr for _, attr in LLM_FACTORY_TARGETS}
URL = "http://127.0.0.1:1"

# Every console script and ``python -m`` module that can lead to a model.
ENTRIES = [
    "kohakuterrarium.__main__",
    "kohakuterrarium.cli",
    "kohakuterrarium.cli.entry.cli",
    "kohakuterrarium.cli.entry.tui",
    "kohakuterrarium.cli.entry.ui",
    "kohakuterrarium.cli.worker.lab_client",
    "kohakuterrarium.cli.run.run",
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


@pytest.mark.parametrize(
    "imported",
    ["kohakuterrarium.bootstrap.llm", ",".join(ENTRIES)],
    ids=["the factories alone", "every entry"],
)
def test_every_factory_is_scripted_whatever_was_imported(tmp_path, script, imported):
    run = _python(tmp_path, PROBE, imported, **{SCRIPT_ENV: str(script)})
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


def test_an_unusable_script_ends_the_process(tmp_path):
    run = _python(
        tmp_path,
        "import kohakuterrarium.validate; print('WENT ON')",
        **{SCRIPT_ENV: str(tmp_path / "missing.json")},
    )
    assert run.returncode == 1
    assert "WENT ON" not in run.stdout
    assert f"{SCRIPT_ENV} is set, but the scripted model cannot be used" in run.stderr


@pytest.mark.parametrize("content", ["{", '{"script": 1}', "[]"])
def test_a_script_without_answers_is_unusable(monkeypatch, script, content):
    script.write_text(content, encoding="utf-8")
    monkeypatch.setenv(SCRIPT_ENV, str(script))
    with pytest.raises(SystemExit, match="cannot be used"):
        scripted_factory()


def test_a_missing_testing_package_is_no_way_to_a_real_model(monkeypatch, script):
    monkeypatch.setenv(SCRIPT_ENV, str(script))
    monkeypatch.setitem(sys.modules, "kohakuterrarium.testing.subprocess_seam", None)
    with pytest.raises(SystemExit, match="cannot be used"):
        scripted_factory()


def test_the_answers_of_a_running_process_can_be_changed(monkeypatch, script):
    monkeypatch.setenv(SCRIPT_ENV, str(script))
    build = scripted_factory()
    assert build("any", llm="arguments").script == [ScriptEntry("SCRIPTED")]
    gated = {"response": "gated", "match": "key", "delay_per_chunk": 0.5}
    script.write_text(json.dumps({"script": ["plain", gated]}), encoding="utf-8")
    assert build().script == [ScriptEntry("plain"), ScriptEntry(**gated)]
    # Half written, or gone: it still answers, and not from a real model.
    script.write_text("{", encoding="utf-8")
    assert build().script == [ScriptEntry("OK")]
    script.unlink()
    assert build().script == [ScriptEntry("OK")]


def test_models_are_built_only_behind_the_factories():
    """A new builder or a new importer of a factory must join the switch."""
    builders, importers = set(), set()
    makers = {"kohakuterrarium.bootstrap.llm", "kohakuterrarium.llm.create"}
    named = modules_naming("Provider(", *makers)
    for module, _path, tree in named:
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = getattr(node.func, "id", getattr(node.func, "attr", ""))
                if name.endswith("Provider") and name[0].isupper():
                    builders.add(module)
            if isinstance(node, ast.ImportFrom) and node.module in makers:
                importers |= {
                    (module, a.name) for a in node.names if a.name in FACTORIES
                }
    own_forks = {m for m in builders if m.startswith("kohakuterrarium.llm.")}
    # These three make only the placeholder without a model.
    assert builders - own_forks == {
        "kohakuterrarium.bootstrap.llm",
        "kohakuterrarium.bootstrap.agent_init",
        "kohakuterrarium.core.agent.model",
        "kohakuterrarium.package_check.configs",
    }
    # The factories themselves stand in their own modules.
    made = {(maker, name) for maker in makers for name in FACTORIES}
    assert importers - made == set(LLM_FACTORY_TARGETS) - made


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

    @pytest.fixture(autouse=True)
    def scripted(self, monkeypatch, tmp_path):
        monkeypatch.setenv(SCRIPT_ENV, "script.json")
        monkeypatch.setenv("KT_SERVER_RUN_DIR", str(tmp_path / "run"))

    @pytest.fixture
    def answer(self, monkeypatch):
        """Set what the server at ``URL`` says of its health."""

        def set_answer(value):
            def get(url, **_):
                assert url == f"{URL}/healthz"
                if isinstance(value, Exception):
                    raise value
                return httpx.Response(200, **value)

            monkeypatch.setattr(scripted_server.httpx, "get", get)

        return set_answer

    @pytest.mark.parametrize(
        "value, reason",
        [
            ({"json": {"status": "ok"}}, "uses real models"),
            ({"text": "<html>"}, "uses real models"),
            ({"json": []}, "uses real models"),
            (httpx.ReadTimeout("busy"), "did not say"),
        ],
        ids=["real models", "a page", "a list", "too busy"],
    )
    def test_a_server_not_known_to_be_scripted_ends_the_command(
        self, answer, value, reason
    ):
        answer(value)
        with pytest.raises(SystemExit, match=reason):
            scripted_server.require_scripted_server(URL)

    @pytest.fixture
    def running(self, monkeypatch):
        """A background server is recorded, and one may attach to it."""
        runtime = {"alive": True, "pid": 1, "state": {"url": "http://0.0.0.0:1"}}
        for module in (serve, serve_on_demand):
            monkeypatch.setattr(module, "_current_runtime", lambda: runtime)

    def _start(self):
        return serve.serve_start_cli(build_parser().parse_args(["serve", "start"]))

    def test_no_command_uses_a_server_with_real_models(
        self, monkeypatch, answer, running
    ):
        answer({"json": {"status": "ok"}})
        for use in (serve_on_demand.ensure_server, self._start):
            with pytest.raises(SystemExit, match="uses real models"):
                use()
        pytest.importorskip("kohakutui")
        ktui_remote = importlib.import_module(
            "kohakuterrarium.terminal.launch.ktui_remote"
        )
        monkeypatch.setattr(ktui_remote, "ktui_unavailable", lambda: "")
        with pytest.raises(SystemExit, match="uses real models"):
            ktui_remote.attach_cli("session", URL)

    def test_a_scripted_server_is_used(self, answer, running, capsys):
        answer({"json": {"status": "ok", "model": "scripted"}})
        assert self._start() == 0
        assert "http://0.0.0.0:1" in capsys.readouterr().out

    def test_with_no_server_there_the_command_goes_on(self, answer):
        answer(httpx.ConnectError("no server"))
        scripted_server.require_scripted_server(URL)

    def test_without_the_variable_no_server_is_asked(self, monkeypatch, answer):
        monkeypatch.delenv(SCRIPT_ENV)
        answer(AssertionError("asked"))
        scripted_server.require_scripted_server(URL)

    async def test_a_server_says_which_models_it_has(self, monkeypatch):
        assert await healthz() == {"status": "ok", "model": "scripted"}
        monkeypatch.delenv(SCRIPT_ENV)
        assert await healthz() == {"status": "ok"}
