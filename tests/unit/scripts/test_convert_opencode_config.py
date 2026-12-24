"""Exercise the standalone converter and load its output with KT."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from kohakuterrarium.llm.profiles.resolve import get_profile
from tests.helpers.scripts import ROOT, load_script

SCRIPT = ROOT / "scripts" / "convert_opencode_config.py"


def _provider(models, sdk="openai-compatible", url="https://example.test/v1"):
    return {
        "npm": f"@ai-sdk/{sdk}",
        "options": {"baseURL": url, "apiKey": "{env:TEAM_KEY}"},
        "models": models,
    }


@pytest.fixture
def convert(tmp_path, capsys):
    """Convert ``source``; returns the exit code, the YAML and the messages."""

    def _convert(source):
        path = tmp_path / "opencode.json"
        text = source if isinstance(source, str) else json.dumps(source)
        path.write_text(text, encoding="utf-8")
        try:
            code = load_script("scripts/convert_opencode_config.py").main([str(path)])
        except SystemExit as stopped:
            code = stopped.code
        return code, *capsys.readouterr()

    return _convert


def test_standalone_yaml_loads_in_kt(tmp_path, monkeypatch):
    # Only the standard library and a private copy of PyYAML are on the child path.
    shutil.copytree(
        Path(yaml.__file__).parent,
        tmp_path / "yaml",
        ignore=shutil.ignore_patterns("__pycache__", "*.so", "*.pyd"),
    )
    script = tmp_path / SCRIPT.name
    shutil.copyfile(SCRIPT, script)
    source = {
        "provider": {
            "team": _provider(
                {
                    "fast": {
                        "id": "vendor/model",
                        "name": "Quick / Model",
                        "options": {"temperature": 0.2},
                        "limit": {"context": 8192, "output": 512},
                    },
                    "slow": {"id": "vendor/model"},
                }
            ),
            "responses": dict(
                _provider(
                    {
                        "demo": {
                            "options": {"reasoningEffort": "low"},
                            "variants": {"high": {"reasoningEffort": "high"}},
                        }
                    },
                    "openai",
                ),
                name="codex",
            ),
            "messages": _provider(
                {"demo": {"options": {"effort": "medium"}}}, "anthropic"
            ),
            "google-test": _provider(
                {
                    "demo": {
                        "options": {"thinkingConfig": {"includeThoughts": True}},
                        "variants": {
                            "high": {"thinkingConfig": {"thinkingLevel": "high"}}
                        },
                    }
                },
                "google",
                "https://example.test/v1beta",
            ),
        }
    }
    path = tmp_path / "source.json"
    path.write_text(json.dumps(source), encoding="utf-8")
    env = dict(os.environ, PYTHONPATH="", KT_CONFIG_DIR=str(tmp_path / "unused"))
    result = subprocess.run(
        [sys.executable, "-B", "-S", str(script), str(path)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        encoding="utf-8",
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "unused").exists()
    data = yaml.safe_load(result.stdout)
    assert data["version"] == 3
    assert data["presets"]["team"]["slow"] == {"model": "vendor/model"}
    assert data["backends"]["responses"] == {
        "backend_type": "codex",
        "base_url": "https://example.test/v1",
        "api_key_env": "TEAM_KEY",
    }
    assert data["backends"]["messages"]["base_url"] == "https://example.test"
    assert (
        data["backends"]["google-test"]["base_url"]
        == "https://example.test/v1beta/openai"
    )
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    (tmp_path / "llm_profiles.yaml").write_text(result.stdout, encoding="utf-8")
    fast = get_profile("team/Quick - Model")
    assert (fast.model, fast.temperature, fast.max_context, fast.max_output) == (
        "vendor/model",
        0.2,
        8192,
        512,
    )
    assert get_profile("responses/demo").backend_native_tools == []
    assert get_profile("responses/demo@reasoning=high").reasoning_effort == "high"
    assert (
        get_profile("messages/demo").extra_body["output_config"]["effort"] == "medium"
    )
    google = get_profile("google-test/demo@reasoning=high")
    assert google.extra_body["extra_body"]["google"]["thinking_config"] == {
        "include_thoughts": True,
        "thinking_level": "HIGH",
    }


def test_partial_conversion_is_static_and_does_not_touch_files(
    convert, tmp_path, monkeypatch
):
    monkeypatch.setenv("EFFORT", "secret-value")
    monkeypatch.setenv("TEAM_KEY", "secret-value")
    existing = tmp_path / "llm_profiles.yaml"
    existing.write_bytes(b"not a config")
    team = _provider(
        {
            "dynamic": {"id": "vendor/{env:MODEL}"},
            "m": {
                "disabled": True,
                "options": {
                    "temperature": 0.5,
                    "reasoningEffort": "{env:EFFORT}",
                    "serviceTier": "priority",
                    "extraBody": {"eos_token": "secret-value", "websocket_mode": True},
                },
                "variants": {
                    "mixed": {"temperature": 0.7, "reasoningEffort": "{file:params}"},
                    "empty": {"disabled": True},
                    "alt": {"disabled": True, "temperature": 0.5},
                },
            },
            "valid": {"options": {"reasoningEffort": "high"}},
        },
        url="https://{env:HOST}:{env:PORT}/v1",
    )
    team.update(whitelist=[], blacklist=["m"], disabled=True)
    source = {
        "disabled_providers": ["team"],
        "provider": {
            "unsupported": {"npm": "other"},
            "team": team,
            "prefix": _provider({}, url="{env:API_BASE}/v1"),
            "literal": dict(
                _provider({}),
                options={"baseURL": "${ENDPOINT}", "apiKey": "secret-value"},
            ),
        },
    }
    code, out, err = convert(source)
    assert code == 0, err
    assert "secret-value" not in out + err
    data = yaml.safe_load(out)
    assert data["backends"]["team"]["base_url"] == "https://${HOST}:${PORT}/v1"
    assert data["backends"]["prefix"]["base_url"] == "${API_BASE}/v1"
    assert data["backends"]["literal"] == {
        "base_url": "${ENDPOINT}",
        "backend_type": "openai",
    }
    assert data["presets"]["team"] == {
        "m": {
            "model": "m",
            "temperature": 0.5,
            "variation_groups": {"variant": {"alt": {"temperature": 0.5}}},
        },
        "valid": {"model": "valid", "extra_body": {"reasoning_effort": "high"}},
    }
    for hint in (
        "filters",
        "dynamic",
        "mixed",
        "unsupported",
        "extraBody",
        "reasoningEffort",
        "apiKey",
    ):
        assert hint in err
    assert existing.read_bytes() == b"not a config"
    assert not existing.with_suffix(".yaml.bak").exists()


@pytest.mark.parametrize(
    "url",
    [
        "https://name:canary@example.test",
        "https://example.test?key=canary",
        "https://example.test:bad",
        "https://example.test/{file:canary}",
        "https://{env:BAD-NAME}/v1",
        "file:///canary",
    ],
)
def test_unsupported_endpoint_isolated(convert, url):
    providers = {"bad": _provider({}, url=url), "ok": _provider({"m": {}})}
    code, out, err = convert({"provider": providers})
    assert code == 0
    assert set(yaml.safe_load(out)["backends"]) == {"ok"}
    assert "bad" in err
    assert "canary" not in out + err


@pytest.mark.parametrize(
    "source",
    [
        "{",
        '{"provider":{},"provider":{}}',
        {"provider": {"unknown": {"npm": "other"}}},
        {
            "provider": {
                "first": _provider({"ok": {}}),
                "second": _provider({"a": {"name": "a/b"}, "b": {"name": "a-b"}}),
            }
        },
    ],
)
def test_fatal_errors_never_emit_partial_yaml(convert, source):
    code, out, err = convert(source)
    assert (code, out) == (1, "")
    assert "error:" in err
