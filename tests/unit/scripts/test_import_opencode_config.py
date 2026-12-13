"""Add-only OpenCode migration and file safety."""

import importlib.util
import json
from copy import deepcopy
from pathlib import Path

import pytest
import yaml

from kohakuterrarium.llm.profiles.resolve import get_profile
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.llm.profiles.variations import (
    apply_patch_map,
    check_variation_groups,
)
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy

SCRIPT_PATH = (
    Path(__file__).resolve().parents[3] / "scripts" / "import_opencode_config.py"
)
spec = importlib.util.spec_from_file_location("import_opencode_config", SCRIPT_PATH)
assert spec is not None and spec.loader is not None
importer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(importer)

URL = "https://example.test/v1"
BACKEND = {"backend_type": "openai", "base_url": URL, "api_key_env": "TEAM_KEY"}


def _source(models=None, *, npm="@ai-sdk/openai-compatible", url=URL):
    return {
        "provider": {
            "team": {
                "npm": npm,
                "name": "Gateway",
                "options": {"baseURL": url, "apiKey": "{env:TEAM_KEY}"},
                "models": {"m": {}} if models is None else models,
            }
        }
    }


def _files(tmp_path, source, destination):
    src = tmp_path / "opencode.json"
    dst = tmp_path / "llm_profiles.yaml"
    src.write_text(json.dumps(source), encoding="utf-8")
    dst.write_text(yaml.safe_dump(destination), encoding="utf-8")
    return src, dst, dst.with_suffix(".yaml.bak")


def test_update_mode_is_unavailable(tmp_path):
    src, dst, backup = _files(tmp_path, _source(), {})
    with pytest.raises(SystemExit) as exc:
        importer.main([str(src), str(dst), "--update-existing"])
    assert exc.value.code == 2
    assert not backup.exists()
    with pytest.raises(TypeError):
        importer.import_config(_source(), {}, update_existing=True)


@pytest.mark.parametrize("version", [2, 4, "3", 3.0, None, True])
def test_reject_unsupported_versions_without_writes(tmp_path, version):
    src, dst, backup = _files(tmp_path, _source(), {"version": version})
    original = dst.read_bytes()
    backup.write_bytes(b"previous backup")
    with pytest.raises(ValueError, match="version"):
        importer.import_config(_source(), {"version": version})
    with pytest.raises(SystemExit):
        importer.main([str(src), str(dst)])
    assert dst.read_bytes() == original
    assert backup.read_bytes() == b"previous backup"


@pytest.mark.parametrize(
    "legacy",
    [
        {"profiles": {"m": {}}},
        {"providers": {"team": BACKEND}},
        {"presets": {"m": {"model": "m"}}},
    ],
)
def test_legacy_layout_is_not_migrated(legacy):
    with pytest.raises(ValueError, match="legacy"):
        importer.import_config(_source(), legacy)


@pytest.mark.parametrize(
    "tools",
    [
        {},
        {"provider_native_tools": None},
        {"provider_native_tools": []},
        {"provider_native_tools": ["image_gen"]},
    ],
)
def test_additions_leave_all_original_definitions_intact(tools):
    backend = dict(
        BACKEND,
        backend_type="codex",
        provider_name="codex",
        custom={"keep": True},
        **tools,
    )
    preset = {
        "model": "m",
        "extra_body": {"reasoning": {"effort": "low"}},
        "variation_groups": {"reasoning": {"personal": {"reasoning_effort": "low"}}},
        "retry_policy": {"max_retries": 3},
    }
    dest = {
        "version": 3,
        "backends": {"team": backend},
        "presets": {"team": {"Manual": preset}},
        "default_model": "team/Manual",
        "subagent_models": {"review": "team/Manual"},
        "other": [1, True],
    }
    original = deepcopy(dest)
    source = _source(
        {"m": {"options": {"reasoningEffort": "high"}, "variants": {}}, "new": {}},
        npm="@ai-sdk/openai",
    )
    merged, n, k, _ = importer.import_config(source, dest)
    assert (n, k) == (0, 1)
    assert dest == original
    assert importer.import_config(source, merged)[0] == merged
    assert merged["presets"]["team"].pop("new")["model"] == "new"
    assert merged == original


@pytest.mark.parametrize("names", ["AB", "BA", "B"])
def test_skip_by_original_model_id_not_alias(names):
    models = {
        key: {"id": "vendor/model", "options": {"temperature": temp}}
        for key, temp in [("A", 0.2), ("B", 0.9)]
    }
    first, n, k, _ = importer.import_config(_source(models), {})
    assert (n, k) == (1, 2)
    assert {name: p["temperature"] for name, p in first["presets"]["team"].items()} == {
        "A": 0.2,
        "B": 0.9,
    }
    first["presets"]["team"].pop("B")
    first["presets"]["team"]["A"]["temperature"] = 0.5
    result, n, k, _ = importer.import_config(
        _source({key: models[key] for key in names}), first
    )
    assert (result, n, k) == (first, 0, 0)


@pytest.mark.parametrize("order", ["xy", "yx"])
def test_cli_keeps_builtin_and_explicit_names(tmp_path, monkeypatch, capsys, order):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    original = get_profile("openai/gpt-5.5").model
    names = {"x": "gpt-5.5", "y": "gpt-5.5 (x)"}
    provider = _source({k: {"name": names[k]} for k in order})["provider"]["team"]
    provider["options"] = {"baseURL": "https://api.openai.com/v1"}
    src, dst, _ = _files(tmp_path, {"provider": {"openai": provider}}, {})
    args = [str(src), str(dst)]
    assert importer.main([*args, "--dry-run"]) == 0
    assert "ADD preset openai/gpt-5.5 (x) 2" in capsys.readouterr().out
    assert importer.main(args) == 0
    assert get_profile("openai/gpt-5.5").model == original
    assert get_profile("openai/gpt-5.5 (x)").model == "y"
    assert get_profile("openai/gpt-5.5 (x) 2").model == "x"
    saved = dst.read_bytes()
    assert importer.main(args) == 0
    assert dst.read_bytes() == saved


def test_ambiguous_new_names_fail():
    with pytest.raises(ValueError, match="Multiple"):
        importer.import_config(
            _source({"a": {"name": "Same"}, "b": {"name": "Same"}}), {}
        )


@pytest.mark.parametrize("order", ["AB", "BA"])
def test_provider_ids_are_independent_even_on_a_shared_endpoint(order):
    providers = {}
    for key in order:
        temp = 0.2 if key == "A" else 0.9
        providers[key] = _source(
            {
                "m": {
                    "options": {"temperature": temp, "extraBody": {"tag": key}},
                    "variants": {"alt": {"temperature": temp / 2}},
                }
            }
        )["provider"]["team"]
    dest = {
        "backends": {"manual": dict(BACKEND, api_dialect="opencode-go")},
        "presets": {"manual": {"m": {"model": "m"}}},
    }
    source = {"provider": providers}
    out, n, k, _ = importer.import_config(source, dest)
    assert (n, k) == (2, 2)
    assert out["backends"]["manual"] == dest["backends"]["manual"]
    assert out["presets"]["manual"] == dest["presets"]["manual"]
    for key, temp in [("A", 0.2), ("B", 0.9)]:
        preset = out["presets"][key]["m"]
        assert preset["temperature"] == temp
        assert preset["extra_body"]["tag"] == key
        assert preset["variation_groups"]["variant"]["alt"]["temperature"] == temp / 2
    providers["B"]["models"]["m"]["options"]["temperature"] = "bad"
    partial, n, k, warnings = importer.import_config(source, dest)
    assert (n, k) == (2, 1)
    assert partial["presets"]["A"] == out["presets"]["A"]
    assert "B" in partial["backends"] and "B" not in partial["presets"]
    assert any("B/m" in w and "temperature" in w for w in warnings)


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("base_url", "https://other.test", "endpoint"),
        ("backend_type", "anthropic", "transport"),
        ("api_key_env", "OTHER_KEY", "credential"),
        ("api_key_env", "", "credential"),
    ],
)
@pytest.mark.parametrize("effective", [False, True])
def test_check_connections_only_for_new_models(field, value, reason, effective):
    backend = {**BACKEND, field: value}
    dest = {"version": 3, "presets": {"team": {"manual": {"model": "m"}}}}
    kwargs = {}
    if effective:
        kwargs["effective_backends"] = {"team": backend}
    else:
        dest["backends"] = {"team": backend}
    assert importer.import_config(_source(), dest, **kwargs)[0] == dest
    with pytest.raises(ValueError, match=reason):
        importer.import_config(_source({"new": {}}), dest, **kwargs)


@pytest.mark.parametrize("key", ["team", "TEAM_KEY"])
def test_stored_credentials_cannot_be_attached_to_new_endpoint(key):
    with pytest.raises(ValueError, match="stored credentials"):
        importer.import_config(_source(), {}, stored_credentials={key})


def test_effective_backend_is_not_materialized():
    merged, n, k, _ = importer.import_config(
        _source(), {}, effective_backends={"team": BACKEND}
    )
    assert (n, k) == (0, 1)
    assert "team" not in merged.get("backends", {})
    assert merged["presets"]["team"]["m"]["model"] == "m"


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://{env:LLM_HOST}/v1", "https://${LLM_HOST}/v1"),
        ("https://${LLM_HOST}/v1", "https://${LLM_HOST}/v1"),
        ("https://{env:HOST}:{env:PORT}/v1", "https://${HOST}:${PORT}/v1"),
        ("https://example.test:{env:PORT}/", "https://example.test:${PORT}"),
        ("{env:URL}", "${URL}"),
        ("https://[::1]:123/v1", "https://[::1]:123/v1"),
    ],
)
def test_url_templates_stay_dynamic(url, expected, monkeypatch):
    monkeypatch.setenv("LLM_HOST", "private.example.test")
    merged = importer.import_config(_source(url=url), {})[0]
    assert merged["backends"]["team"]["base_url"] == expected


@pytest.mark.parametrize(
    "url",
    [
        "example.test",
        "file:///v1",
        "https:///v1",
        "https://example.test:bad",
        "https://example.test:65536",
        "https://user:canary@example.test",
        "https://{env:USER}@example.test",
        "https://{env:HOST}:bad",
        "https://example.test:bad:{env:PORT}",
        "https://example.test?key=canary",
        "https://example.test#canary",
    ],
)
def test_invalid_urls_are_rejected(url):
    with pytest.raises(ValueError) as exc:
        importer.import_config(_source(url=url), {})
    assert "canary" not in str(exc.value)


@pytest.mark.parametrize(
    "key", ["Authorization", "x-api-key", "Cookie", "apiKey", "X-Vendor-Api-Key"]
)
def test_nested_secrets_rejected(key):
    with pytest.raises(ValueError) as exc:
        importer.import_config(
            _source({"m": {"options": {"extraBody": {"nested": [{key: "canary"}]}}}}),
            {},
        )
    assert "canary" not in str(exc.value)


def test_cli_imports_static_definitions_despite_filters_and_unsupported_entries(
    tmp_path, capsys, monkeypatch
):
    monkeypatch.setenv("MODEL_ID", "private-value")
    source = _source(
        {
            "old": {},
            "broken": {"limit": {"context": 0}},
            "wrong": {"options": {"temperature": True, "unknown": 1}},
            "malformed": [],
            "dynamic": {"id": "{env:MODEL_ID}"},
            "embedded": {"id": "vendor/{env:MODEL_ID}"},
            "unsupported": {"options": {"parallelToolCalls": True}},
            "override": {"provider": {"npm": "@ai-sdk/anthropic"}},
            "new": {
                "disabled": True,
                "variants": {
                    "empty,name": {"disabled": True},
                    "bad,name": {"temperature": 0.4},
                    "invalid": {"reasoningEffort": 2},
                    "bad": {"unknown": True},
                    "fast": {"enabled": False, "temperature": 0.2},
                },
            },
        }
    )
    source.update(enabled_providers=[], disabled_providers=["team"])
    source["provider"]["team"].update(
        disabled=True, whitelist=["old"], blacklist=["new"]
    )
    source["provider"]["other"] = {"npm": "unsupported"}
    source["provider"]["bad-sdk"] = {"npm": []}
    source["provider"]["bad-url"] = _source(url=False)["provider"]["team"]
    source["provider"]["missing"] = {"npm": "@ai-sdk/openai"}
    original = {
        "version": 3,
        "backends": {"team": BACKEND},
        "presets": {"team": {"manual": {"model": "old"}}},
    }
    src, dst, backup = _files(tmp_path, source, original)
    args = [str(src), str(dst)]
    before = dst.read_bytes()
    assert importer.main([*args, "--dry-run"]) == 0
    preview = capsys.readouterr()
    assert "ADD preset team/new" in preview.out
    assert "SKIP model team/old" in preview.out
    assert dst.read_bytes() == before and not backup.exists()
    assert importer.main(args) == 0
    warnings = capsys.readouterr().err
    assert warnings == preview.err
    for item in (
        "filters",
        "dynamic",
        "embedded",
        "parallelToolCalls",
        "override",
        "bad,name",
        "invalid",
        "unknown",
        "broken",
        "wrong",
        "malformed",
        "bad-sdk",
        "bad-url",
        "other",
        "missing",
    ):
        assert item in warnings
    assert "empty,name" not in warnings
    saved = dst.read_bytes()
    assert b"MODEL_ID" not in saved and b"private-value" not in saved
    result = yaml.safe_load(saved)
    assert result["presets"]["team"].pop("new")["variation_groups"] == {
        "variant": {"fast": {"temperature": 0.2}}
    }
    assert result == original
    assert importer.main(args) == 0
    assert dst.read_bytes() == saved and backup.read_bytes() == before


def test_provider_conversion_and_variant_selection():
    providers = {}

    def add(name, npm, options, alt):
        providers[name] = _source(
            {
                "m": {
                    "options": options,
                    "variants": {"alt": alt, "off": {"disabled": True}},
                    "limit": {"context": 100000, "output": 4096},
                }
            },
            npm=npm,
        )["provider"]["team"]

    add(
        "compat",
        "@ai-sdk/openai-compatible",
        {"reasoningEffort": "high"},
        {"reasoningEffort": "low"},
    )
    add(
        "responses",
        "@ai-sdk/openai",
        {
            "reasoningEffort": "high",
            "reasoningSummary": "auto",
            "serviceTier": "priority",
            "textVerbosity": "low",
        },
        {"reasoningEffort": "medium"},
    )
    add(
        "claude",
        "@ai-sdk/anthropic",
        {"effort": "high", "thinking": {"type": "enabled", "budgetTokens": 8000}},
        {"effort": "low", "thinking": {"budgetTokens": 1000}},
    )
    add(
        "google",
        "@ai-sdk/google",
        {"thinkingConfig": {"thinkingLevel": "medium", "includeThoughts": True}},
        {"thinkingConfig": {"thinkingLevel": "high"}},
    )
    source = {"provider": providers, "enabled_providers": list(providers)}
    providers["ignored"] = {"npm": "unsupported"}
    out, n, k, _ = importer.import_config(source, {})
    assert (n, k) == (4, 4)
    assert out["version"] == 3
    assert out["backends"]["claude"]["base_url"] == "https://example.test"
    assert out["backends"]["google"]["base_url"] == URL + "/openai"
    assert out["presets"]["google"]["m"]["api_dialect"] == "gemini"
    assert out["presets"]["responses"]["m"]["service_tier"] == "priority"
    selected = {}
    for key, backend in out["backends"].items():
        assert LLMBackend.from_dict(key, backend).api_key_env == "TEAM_KEY"
        preset = out["presets"][key]["m"]
        assert (preset["max_context"], preset["max_output"]) == (100000, 4096)
        groups = preset["variation_groups"]
        check_variation_groups(groups)
        assert set(groups["reasoning"]) == {"alt"}
        selected[key] = apply_patch_map(preset, groups["reasoning"]["alt"])
    assert selected["compat"]["extra_body"]["reasoning_effort"] == "low"
    assert selected["responses"]["reasoning_effort"] == "medium"
    assert selected["responses"]["extra_body"] == {
        "reasoning": {"summary": "auto"},
        "text": {"verbosity": "low"},
    }
    assert selected["claude"]["extra_body"]["thinking"] == {
        "type": "enabled",
        "budget_tokens": 1000,
    }
    assert selected["claude"]["extra_body"]["output_config"]["effort"] == "low"
    assert (
        selected["google"]["extra_body"]["extra_body"]["google"]["thinking_config"][
            "thinking_level"
        ]
        == "HIGH"
    )


def test_reasoning_variant_pins_declared_fields_only():
    source = _source(
        {
            "m": {
                "options": {"reasoningEffort": "high"},
                "variants": {"default": {"reasoningEffort": "high"}},
            }
        }
    )
    preset = importer.import_config(source, {})[0]["presets"]["team"]["m"]
    patch = preset["variation_groups"]["reasoning"]["default"]
    assert patch == {"extra_body.reasoning_effort": "high"}
    assert apply_patch_map(
        {"extra_body": {"reasoning_effort": "low", "custom": 1}}, patch
    )["extra_body"] == {"reasoning_effort": "high", "custom": 1}


@pytest.mark.parametrize("key", ["a.b", "", "plain"])
def test_raw_body_patch_preserves_literal_keys_and_types(key):
    source = _source(
        {
            "m": {
                "options": {
                    "temperature": 0.5,
                    "extraBody": {"flags": {key: True}, "custom": None},
                },
                "variants": {
                    "alt": {
                        "temperature": 0.5,
                        "extraBody": {"flags": {key: 1}, "custom": {"enabled": True}},
                    }
                },
            }
        }
    )
    preset = importer.import_config(source, {})[0]["presets"]["team"]["m"]
    preset["temperature"] = 0.9
    result = apply_patch_map(preset, preset["variation_groups"]["variant"]["alt"])
    assert result["temperature"] == 0.5
    assert result["extra_body"]["custom"] == {"enabled": True}
    assert type(result["extra_body"]["flags"][key]) is int


def test_cli_preview_backup_lock_and_noop(tmp_path, capsys, monkeypatch):
    config = _source(
        {"m": {"options": {"extraBody": {"tag": "private-field"}}}},
        url="https://{env:LLM_HOST}/v1",
    )
    config["provider"]["team"]["options"]["apiKey"] = "literal-canary"
    src, dst, backup = _files(
        tmp_path, config, {"version": 3, "default_model": "other/model"}
    )
    args = [str(src), str(dst)]
    before = dst.read_bytes()
    assert importer.main([*args, "--dry-run"]) == 0
    preview = capsys.readouterr()
    assert "ADD backend team" in preview.out and "ADD preset team/m" in preview.out
    assert (
        "private-field" not in preview.out
        and "literal-canary" not in preview.out + preview.err
    )
    assert not backup.exists() and dst.read_bytes() == before
    write = importer._write_yaml

    def check_locked(path, data):
        lock = FileLock(path.with_suffix(".yaml.lock"))
        try:
            with pytest.raises(FileLockBusy):
                lock.acquire()
        finally:
            lock.release()
        return write(path, data)

    monkeypatch.setattr(importer, "_write_yaml", check_locked)
    assert importer.main(args) == 0
    saved = dst.read_bytes()
    assert backup.read_bytes() == before and b"literal-canary" not in saved
    assert yaml.safe_load(saved)["default_model"] == "other/model"
    assert importer.main([*args, "--dry-run"]) == 0
    assert "SKIP" in capsys.readouterr().out
    assert importer.main(args) == 0
    assert dst.read_bytes() == saved and backup.read_bytes() == before


@pytest.mark.parametrize(
    "failure",
    [
        "late-credential",
        "unsafe-url",
        "duplicate-json",
        "duplicate-yaml",
        "backup-source",
    ],
)
def test_cli_failure_preserves_files(tmp_path, failure):
    config = _source()
    config["provider"]["second"] = _source(
        {
            "bad": {
                "variants": {
                    "unsafe": {"extraBody": {"apiKey": "canary"}, "unknown": True}
                }
            }
        }
    )["provider"]["team"]
    if failure == "unsafe-url":
        config["provider"]["second"] = dict(
            _source(url="https://user:canary@example.test")["provider"]["team"], name=[]
        )
    elif failure == "late-credential":
        config["provider"]["second"]["models"]["bad"]["id"] = "{env:MODEL_ID}"
    src, dst, backup = _files(tmp_path, config, {"version": 3})
    backup.write_bytes(b"prior")
    if failure == "duplicate-json":
        src.write_text('{"provider":{},"provider":{}}', encoding="utf-8")
    elif failure == "duplicate-yaml":
        dst.write_text("version: 3\nversion: 3\n", encoding="utf-8")
        src.write_text(json.dumps(_source()), encoding="utf-8")
    elif failure == "backup-source":
        backup.write_text(json.dumps(_source()), encoding="utf-8")
        src = backup
    original = dst.read_bytes(), backup.read_bytes()
    with pytest.raises(SystemExit):
        importer.main([str(src), str(dst)])
    assert (dst.read_bytes(), backup.read_bytes()) == original


def test_failed_replace_keeps_original_profile(tmp_path, monkeypatch):
    src, dst, backup = _files(tmp_path, _source(), {"version": 3})
    original = dst.read_bytes()
    replace = importer.os.replace

    def fail_destination(staging, path):
        if path == dst:
            raise OSError("write failed")
        replace(staging, path)

    monkeypatch.setattr(importer.os, "replace", fail_destination)
    with pytest.raises(SystemExit):
        importer.main([str(src), str(dst)])
    assert dst.read_bytes() == backup.read_bytes() == original


def test_backup_symlink_does_not_overwrite_target(tmp_path):
    src, dst, backup = _files(tmp_path, _source(), {"version": 3})
    target = tmp_path / "unrelated"
    target.write_bytes(b"original")
    try:
        backup.symlink_to(target)
    except OSError:
        pytest.skip("Symlinks unavailable")
    assert importer.main([str(src), str(dst)]) == 0
    assert target.read_bytes() == b"original"
    assert not backup.is_symlink()
