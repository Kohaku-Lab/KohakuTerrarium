"""Unit tests for the OpenCode LLM profile importer."""

import importlib.util
import json
from pathlib import Path

import pytest
import yaml

from kohakuterrarium.llm.profiles.backends import validate_persistable_backend_dialect
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.llm.profiles.variations import (
    apply_patch_map,
    apply_variation_groups,
    check_variation_groups,
)
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy

SCRIPT_PATH = (
    Path(__file__).resolve().parents[3] / "scripts" / "import_opencode_config.py"
)


def _load_script():
    spec = importlib.util.spec_from_file_location("import_opencode_config", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


importer = _load_script()


def _update_config(source, destination, **kwargs):
    kwargs.setdefault("update_existing", True)
    return importer.import_config(source, destination, **kwargs)


def _source():
    return {
        "enabled_providers": ["compat", "responses", "claude", "google"],
        "provider": {
            "compat": {
                "name": "Compatible",
                "npm": "@ai-sdk/openai-compatible",
                "options": {
                    "apiKey": "{env:COMPAT_TOKEN}",
                    "baseURL": "https://example.test/compat/",
                },
                "models": {
                    "vendor/model": {
                        "name": "Friendly / Model",
                        "limit": {"context": 100000, "output": 4096},
                        "options": {"reasoningEffort": "high"},
                        "variants": {
                            "high": {"reasoningEffort": "high"},
                            "low": {"reasoningEffort": "low"},
                            "off": {"disabled": True},
                        },
                    }
                },
            },
            "responses": {
                "name": "Responses",
                "npm": "@ai-sdk/openai",
                "options": {
                    "apiKey": "literal-secret-canary",
                    "baseURL": "https://example.test/openai/v1",
                },
                "models": {
                    "gpt-x": {
                        "options": {
                            "reasoningEffort": "high",
                            "reasoningSummary": "auto",
                            "serviceTier": "priority",
                            "textVerbosity": "low",
                            "include": ["reasoning.encrypted_content"],
                        },
                        "variants": {"medium": {"reasoningEffort": "medium"}},
                    }
                },
            },
            "claude": {
                "npm": "@ai-sdk/anthropic",
                "options": {"baseURL": "https://example.test/anthropic/v1"},
                "models": {
                    "claude-x": {
                        "options": {
                            "effort": "high",
                            "thinking": {
                                "type": "enabled",
                                "budgetTokens": 8000,
                            },
                        },
                        "variants": {
                            "low": {
                                "effort": "low",
                                "thinking": {"budgetTokens": 1000},
                            }
                        },
                    }
                },
            },
            "google": {
                "npm": "@ai-sdk/google",
                "options": {"baseURL": "https://example.test/google/v1beta"},
                "models": {
                    "gemini-x": {
                        "options": {
                            "thinkingConfig": {
                                "includeThoughts": True,
                                "thinkingLevel": "medium",
                            }
                        },
                        "variants": {
                            "high": {"thinkingConfig": {"thinkingLevel": "high"}}
                        },
                    }
                },
            },
            "ignored": {
                "npm": "unsupported-package",
                "options": {"baseURL": "https://unused.test"},
            },
        },
    }


def _destination():
    return {
        "version": 3,
        "default_model": "other/custom",
        "subagent_models": {"explore": "other/custom"},
        "backends": {
            "other": {"backend_type": "openai", "base_url": "https://other.test"},
            "responses": {
                "backend_type": "codex",
                "base_url": "https://example.test/openai/v1",
                "api_key_env": "EXISTING_TOKEN",
                "provider_native_tools": ["image_gen"],
            },
        },
        "presets": {
            "other": {"custom": {"model": "other-model"}},
            "compat": {
                "Friendly - Model": {"model": "vendor/model"},
                "Custom": {"model": "custom-model"},
            },
        },
    }


def test_translates_providers_models_variants_and_merges_existing_data():
    merged, backend_count, preset_count, warnings = _update_config(
        _source(), _destination()
    )

    assert (backend_count, preset_count) == (4, 4)
    assert merged["default_model"] == "other/custom"
    assert merged["subagent_models"] == {"explore": "other/custom"}
    assert merged["backends"]["other"] == _destination()["backends"]["other"]
    assert merged["presets"]["other"] == {"custom": {"model": "other-model"}}
    assert "ignored" not in merged["backends"]

    compat = merged["backends"]["compat"]
    assert compat == {
        "backend_type": "openai",
        "base_url": "https://example.test/compat",
        "provider_name": "Compatible",
        "api_key_env": "COMPAT_TOKEN",
    }
    assert set(merged["presets"]["compat"]) == {"Friendly - Model", "Custom"}
    model = merged["presets"]["compat"]["Friendly - Model"]
    assert model["model"] == "vendor/model"
    assert model["max_context"] == 100000
    assert model["max_output"] == 4096
    assert model["extra_body"] == {"reasoning_effort": "high"}
    assert model["variation_groups"] == {
        "reasoning": {
            "high": {"extra_body.reasoning_effort": "high"},
            "low": {"extra_body.reasoning_effort": "low"},
        }
    }

    responses = merged["backends"]["responses"]
    assert responses["backend_type"] == "codex"
    assert responses["api_key_env"] == "EXISTING_TOKEN"
    assert responses["provider_native_tools"] == ["image_gen"]
    assert "literal-secret-canary" not in yaml.safe_dump(merged)
    assert "literal-secret-canary" not in " ".join(warnings)
    response_model = merged["presets"]["responses"]["gpt-x"]
    assert response_model["reasoning_effort"] == "high"
    assert response_model["service_tier"] == "priority"
    assert response_model["extra_body"]["reasoning"] == {"summary": "auto"}
    assert response_model["extra_body"]["text"] == {"verbosity": "low"}
    assert response_model["variation_groups"]["reasoning"]["medium"] == {
        "reasoning_effort": "medium"
    }

    assert merged["backends"]["claude"]["base_url"] == (
        "https://example.test/anthropic"
    )
    claude = merged["presets"]["claude"]["claude-x"]
    assert claude["extra_body"]["thinking"] == {
        "type": "enabled",
        "budget_tokens": 8000,
    }
    assert claude["variation_groups"]["reasoning"]["low"] == {
        "extra_body.output_config.effort": "low",
        "extra_body.thinking.budget_tokens": 1000,
    }

    assert merged["backends"]["google"]["base_url"] == (
        "https://example.test/google/v1beta/openai"
    )
    assert "api_dialect" not in merged["backends"]["google"]
    google = merged["presets"]["google"]["gemini-x"]
    assert google["api_dialect"] == "gemini"
    thinking = google["extra_body"]["extra_body"]["google"]["thinking_config"]
    assert thinking == {"include_thoughts": True, "thinking_level": "MEDIUM"}
    assert google["variation_groups"]["reasoning"]["high"] == {
        "extra_body.extra_body.google.thinking_config.thinking_level": "HIGH"
    }


def test_dry_run_write_backup_and_repeat_are_safe(tmp_path, capsys):
    source = tmp_path / "opencode.json"
    destination = tmp_path / "llm_profiles.yaml"
    config = _source()
    config["enabled_providers"] = ["compat"]
    source.write_text(json.dumps(config), encoding="utf-8")
    original = yaml.safe_dump(_destination(), sort_keys=False)
    destination.write_text(original, encoding="utf-8")

    assert (
        importer.main([str(source), str(destination), "--dry-run", "--update-existing"])
        == 0
    )
    assert destination.read_text(encoding="utf-8") == original
    assert not destination.with_name(destination.name + ".bak").exists()
    assert "Would import 1 backends and 1 presets" in capsys.readouterr().out

    assert importer.main([str(source), str(destination), "--update-existing"]) == 0
    backup = destination.with_name(destination.name + ".bak")
    assert backup.read_text(encoding="utf-8") == original
    first = destination.read_bytes()
    loaded = yaml.safe_load(first)
    assert loaded["default_model"] == "other/custom"
    assert loaded["presets"]["compat"]["Friendly - Model"]["model"] == "vendor/model"

    assert importer.main([str(source), str(destination), "--update-existing"]) == 0
    assert destination.read_bytes() == first
    assert backup.read_text(encoding="utf-8") == original


def test_invalid_model_option_does_not_touch_destination(tmp_path, capsys):
    source = tmp_path / "opencode.json"
    destination = tmp_path / "llm_profiles.yaml"
    config = _source()
    config["enabled_providers"] = ["compat"]
    config["provider"]["compat"]["models"]["vendor/model"]["options"] = {
        "unknownSetting": "private-value"
    }
    source.write_text(json.dumps(config), encoding="utf-8")
    original = b"version: 3\ndefault_model: keep/me\n"
    destination.write_bytes(original)

    with pytest.raises(SystemExit) as caught:
        importer.main([str(source), str(destination), "--update-existing"])

    assert caught.value.code == 1
    error = capsys.readouterr().err
    assert "unknownSetting" in error
    assert "private-value" not in error
    assert destination.read_bytes() == original
    assert not destination.with_name(destination.name + ".bak").exists()


def test_preset_name_collision_is_rejected():
    source = _source()
    source["enabled_providers"] = ["compat"]
    destination = _destination()
    destination["presets"]["compat"]["Friendly - Model"] = {"model": "another-model"}

    with pytest.raises(ValueError, match="already refers to model"):
        _update_config(source, destination)


def test_existing_provider_endpoint_change_is_rejected():
    destination = _destination()
    destination["backends"]["responses"]["base_url"] = "https://old.test"

    with pytest.raises(ValueError, match="endpoint change"):
        _update_config(_source(), destination)


@pytest.mark.parametrize(
    "location,value",
    [
        ("baseURL", "https://example.test/v1?api_key=url-secret-canary"),
        ("baseURL", "https://user:url-secret-canary@example.test/v1"),
        ("extraBody", {"nested": {"apiKey": "body-secret-canary"}}),
        ("extra_body", {"headers": {"Authorization": "body-secret-canary"}}),
    ],
)
def test_credentials_cannot_leak_through_urls_or_raw_bodies(location, value):
    source = _source()
    source["enabled_providers"] = ["compat"]
    if location == "baseURL":
        source["provider"]["compat"]["options"]["baseURL"] = value
    else:
        source["provider"]["compat"]["models"]["vendor/model"]["options"] = {
            location: value
        }

    with pytest.raises(ValueError) as caught:
        _update_config(source, _destination())

    assert "canary" not in str(caught.value)


def test_backup_path_cannot_overwrite_source(tmp_path):
    destination = tmp_path / "llm_profiles.yaml"
    source = tmp_path / "llm_profiles.yaml.bak"
    config = _source()
    config["enabled_providers"] = ["compat"]
    original_source = json.dumps(config)
    source.write_text(original_source, encoding="utf-8")
    destination.write_text("version: 3\n", encoding="utf-8")

    with pytest.raises(SystemExit) as caught:
        importer.main([str(source), str(destination), "--update-existing"])

    assert caught.value.code == 1
    assert source.read_text(encoding="utf-8") == original_source


def test_backup_symlink_cannot_overwrite_its_target(tmp_path):
    source = tmp_path / "opencode.json"
    destination = tmp_path / "llm_profiles.yaml"
    unrelated = tmp_path / "unrelated"
    backup = tmp_path / "llm_profiles.yaml.bak"
    config = _source()
    config["enabled_providers"] = ["compat"]
    source.write_text(json.dumps(config), encoding="utf-8")
    destination.write_text("version: 3\n", encoding="utf-8")
    unrelated.write_text("keep", encoding="utf-8")
    backup.symlink_to(unrelated)

    importer.main([str(source), str(destination), "--update-existing"])

    assert unrelated.read_text(encoding="utf-8") == "keep"


def test_model_id_override_selects_the_wire_model():
    source = _source()
    source["enabled_providers"] = ["compat"]
    source["provider"]["compat"]["models"] = {
        "local-alias": {"id": "upstream-id", "name": "Aliased"}
    }

    merged, _, _, _ = _update_config(source, _destination())

    assert merged["presets"]["compat"]["Aliased"]["model"] == "upstream-id"


def test_matching_preset_retains_custom_fields_and_migrates_version():
    destination = _destination()
    destination["version"] = 2
    destination["presets"]["compat"]["Friendly - Model"] = {
        "model": "vendor/model",
        "context_aliases": {"long": 123456},
        "retry_policy": {"max_retries": 7},
        "extra_body": {"websocket_mode": True},
        "variation_groups": {"speed": {"fast": {"service_tier": "priority"}}},
    }
    source = _source()
    source["enabled_providers"] = ["compat"]

    merged, _, _, _ = _update_config(source, destination)

    assert merged["version"] == 3
    preset = merged["presets"]["compat"]["Friendly - Model"]
    assert preset["context_aliases"] == {"long": 123456}
    assert preset["retry_policy"] == {"max_retries": 7}
    assert preset["extra_body"] == {
        "websocket_mode": True,
        "reasoning_effort": "high",
    }
    assert preset["variation_groups"]["speed"] == {"fast": {"service_tier": "priority"}}
    assert set(preset["variation_groups"]["reasoning"]) == {"high", "low"}
    base = {key: value for key, value in preset.items() if key != "variation_groups"}
    low = apply_patch_map(base, preset["variation_groups"]["reasoning"]["low"])
    assert low["extra_body"] == {
        "websocket_mode": True,
        "reasoning_effort": "low",
    }


def test_variant_patch_reconstructs_scalar_dotted_and_typed_changes():
    source = _source()
    source["enabled_providers"] = ["compat"]
    source["provider"]["compat"]["models"]["vendor/model"]["options"] = {
        "extraBody": {"x": 1, "literal.dot": 1}
    }
    source["provider"]["compat"]["models"]["vendor/model"]["variants"] = {
        "changed": {"extraBody": {"x": {"y": 2}, "literal.dot": True}}
    }

    merged, _, _, _ = _update_config(source, _destination())
    preset = merged["presets"]["compat"]["Friendly - Model"]
    base = {key: value for key, value in preset.items() if key != "variation_groups"}
    patch = preset["variation_groups"]["variant"]["changed"]
    converted = apply_patch_map(base, patch)

    assert converted["extra_body"] == {"x": {"y": 2}, "literal.dot": True}
    assert type(converted["extra_body"]["literal.dot"]) is bool


@pytest.mark.parametrize(
    "options,variants,error",
    [
        ({"reasoningEffort": 2}, {}, "reasoningEffort"),
        ({}, {"": {"reasoningEffort": "low"}}, "empty"),
    ],
)
def test_invalid_generated_preset_fields_are_rejected(options, variants, error):
    source = _source()
    source["enabled_providers"] = ["compat"]
    model = source["provider"]["compat"]["models"]["vendor/model"]
    model["options"] = options
    model["variants"] = variants

    with pytest.raises(ValueError, match=error):
        _update_config(source, _destination())


def test_legacy_provider_bucket_is_migrated_without_losing_backends():
    destination = _destination()
    destination["providers"] = destination.pop("backends")

    merged, _, _, _ = _update_config(_source(), destination)

    assert "providers" not in merged
    assert merged["backends"]["other"] == destination["providers"]["other"]


def test_legacy_flat_preset_name_collision_is_rejected():
    destination = _destination()
    destination["presets"]["compat"] = {
        "model": "vendor/model",
        "provider": "compat",
    }
    source = _source()
    source["enabled_providers"] = ["compat"]

    with pytest.raises(ValueError, match="legacy flat preset"):
        _update_config(source, destination)


def test_nested_provider_options_cannot_contain_credentials():
    source = _source()
    source["enabled_providers"] = ["claude"]
    model = source["provider"]["claude"]["models"]["claude-x"]
    model["options"]["thinking"]["apiKey"] = "nested-secret-canary"

    with pytest.raises(ValueError) as caught:
        _update_config(source, _destination())

    assert "nested-secret-canary" not in str(caught.value)


def test_reimport_replaces_managed_variant_options():
    destination = _destination()
    destination["presets"]["compat"]["Friendly - Model"] = {
        "model": "vendor/model",
        "extra_body": {"reasoning_effort": "high"},
        "variation_groups": {
            "reasoning": {
                "low": {"reasoning_effort": "low"},
                "stale": {"reasoning_effort": "max"},
            }
        },
    }
    source = _source()
    source["enabled_providers"] = ["compat"]
    model = source["provider"]["compat"]["models"]["vendor/model"]
    model["variants"] = {
        "low": {"reasoningEffort": "high"},
        "stale": {"disabled": True},
    }

    merged, _, _, _ = _update_config(source, destination)

    groups = merged["presets"]["compat"]["Friendly - Model"]["variation_groups"]
    assert groups == {"reasoning": {"low": {"extra_body.reasoning_effort": "high"}}}


def test_imported_and_custom_variants_compose_in_either_order():
    destination = _destination()
    destination["presets"]["compat"]["Friendly - Model"] = {
        "model": "vendor/model",
        "variation_groups": {
            "request": {"fast": {"extra_body.fast": True}},
        },
    }
    source = _source()
    source["enabled_providers"] = ["compat"]

    merged, _, _, _ = _update_config(source, destination)
    preset = merged["presets"]["compat"]["Friendly - Model"]
    base = {key: value for key, value in preset.items() if key != "variation_groups"}

    for selections in (
        {"request": "fast", "reasoning": "low"},
        {"reasoning": "low", "request": "fast"},
    ):
        converted = apply_variation_groups(base, preset["variation_groups"], selections)
        assert converted["extra_body"]["fast"] is True
        assert converted["extra_body"]["reasoning_effort"] == "low"


def test_overlapping_custom_and_imported_variants_are_rejected():
    destination = _destination()
    destination["presets"]["compat"]["Friendly - Model"] = {
        "model": "vendor/model",
        "variation_groups": {"request": {"fast": {"extra_body": {"fast": True}}}},
    }
    source = _source()
    source["enabled_providers"] = ["compat"]

    with pytest.raises(ValueError, match="conflicts with existing variation"):
        _update_config(source, destination)


def test_variant_raw_body_overrides_inherited_named_option():
    source = _source()
    source["enabled_providers"] = ["compat"]
    model = source["provider"]["compat"]["models"]["vendor/model"]
    model["variants"] = {"low": {"extra_body": {"reasoning_effort": "low"}}}

    merged, _, _, _ = _update_config(source, _destination())
    preset = merged["presets"]["compat"]["Friendly - Model"]
    base = {key: value for key, value in preset.items() if key != "variation_groups"}
    low = apply_patch_map(base, preset["variation_groups"]["reasoning"]["low"])

    assert low["extra_body"]["reasoning_effort"] == "low"


@pytest.mark.parametrize("name", ["a,b", "a=b", " low "])
def test_unselectable_variant_names_are_rejected(name):
    source = _source()
    source["enabled_providers"] = ["compat"]
    model = source["provider"]["compat"]["models"]["vendor/model"]
    model["variants"] = {name: {"reasoningEffort": "low"}}

    with pytest.raises(ValueError, match="not selectable"):
        _update_config(source, _destination())


def test_effective_backend_collision_is_rejected_without_explicit_backend():
    source = _source()
    source["enabled_providers"] = ["compat"]

    with pytest.raises(ValueError, match="endpoint change"):
        _update_config(
            source,
            _destination(),
            effective_backends={
                "compat": {"base_url": "https://old.test", "backend_type": "openai"}
            },
        )


@pytest.mark.parametrize(
    "url",
    [
        "/",
        "not a URL",
        "https://example.test:notaport/v1",
        "https://gateway.example:99999/{env:API_VERSION}",
        "ftp://gateway.example/{env:API_VERSION}",
    ],
)
def test_invalid_literal_base_urls_are_rejected(url):
    source = _source()
    source["enabled_providers"] = ["compat"]
    source["provider"]["compat"]["options"]["baseURL"] = url

    with pytest.raises(ValueError, match="baseURL"):
        _update_config(source, _destination())


def test_vendor_api_key_header_is_rejected():
    source = _source()
    source["enabled_providers"] = ["compat"]
    model = source["provider"]["compat"]["models"]["vendor/model"]
    model["options"] = {"extraBody": {"headers": {"X-Goog-Api-Key": "canary"}}}

    with pytest.raises(ValueError):
        _update_config(source, _destination())


def test_effective_backend_credentials_and_tools_are_preserved():
    source = _source()
    source["enabled_providers"] = ["compat"]
    source["provider"]["compat"]["options"]["apiKey"] = ""

    merged, _, _, _ = _update_config(
        source,
        {},
        effective_backends={
            "compat": {
                "base_url": "https://example.test/compat/",
                "backend_type": "openai",
                "api_key_env": "EFFECTIVE_TOKEN",
                "provider_native_tools": ["image_gen"],
            }
        },
    )

    backend = merged["backends"]["compat"]
    assert backend["api_key_env"] == "EFFECTIVE_TOKEN"
    assert backend["provider_native_tools"] == ["image_gen"]


def test_google_import_uses_preset_dialect_for_fixed_builtin_name():
    source = _source()
    source["enabled_providers"] = ["gemini"]
    source["provider"]["gemini"] = source["provider"].pop("google")
    source["provider"]["gemini"]["options"][
        "baseURL"
    ] = "https://generativelanguage.googleapis.com/v1beta"

    merged, _, _, _ = _update_config(
        source,
        {},
        effective_backends={
            "gemini": {
                "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
                "backend_type": "openai",
                "api_key_env": "GEMINI_API_KEY",
            }
        },
    )

    backend = merged["backends"]["gemini"]
    assert backend["api_key_env"] == "GEMINI_API_KEY"
    assert "api_dialect" not in backend
    validate_persistable_backend_dialect(LLMBackend.from_dict("gemini", backend))
    assert merged["presets"]["gemini"]["gemini-x"]["api_dialect"] == "gemini"


def test_backend_transport_change_and_custom_dialect_are_handled():
    destination = _destination()
    destination["backends"]["compat"] = {
        "backend_type": "openai",
        "base_url": "https://example.test/compat",
        "api_dialect": "gemini",
    }
    source = _source()
    source["enabled_providers"] = ["compat"]

    merged, _, _, _ = _update_config(source, destination)
    assert merged["backends"]["compat"]["api_dialect"] == "gemini"

    destination["backends"]["compat"]["backend_type"] = "codex"
    with pytest.raises(ValueError, match="transport change"):
        _update_config(source, destination)


def test_omitted_limits_preserve_existing_values():
    destination = _destination()
    destination["presets"]["compat"]["Friendly - Model"]["max_output"] = 4096
    source = _source()
    source["enabled_providers"] = ["compat"]
    model = source["provider"]["compat"]["models"]["vendor/model"]
    del model["limit"]["output"]

    merged, _, _, _ = _update_config(source, destination)

    preset = merged["presets"]["compat"]["Friendly - Model"]
    assert preset["max_context"] == 100000
    assert preset["max_output"] == 4096


def test_legacy_profiles_are_rejected_instead_of_shadowed():
    destination = _destination()
    destination["profiles"] = {
        "Friendly - Model": {"provider": "compat", "model": "vendor/model"}
    }
    source = _source()
    source["enabled_providers"] = ["compat"]

    with pytest.raises(ValueError, match="legacy"):
        _update_config(source, destination)


def test_nonempty_backends_does_not_discard_legacy_providers():
    destination = _destination()
    destination["providers"] = {"legacy": {"backend_type": "openai"}}

    merged, _, _, _ = _update_config(_source(), destination)

    assert merged["providers"] == destination["providers"]


def test_no_change_detection_distinguishes_booleans_from_integers(tmp_path):
    source = tmp_path / "opencode.json"
    destination = tmp_path / "llm_profiles.yaml"
    config = _source()
    config["enabled_providers"] = ["compat"]
    model = config["provider"]["compat"]["models"]["vendor/model"]
    model["options"] = {"extraBody": {"flag": 1}}
    model["variants"] = {}
    source.write_text(json.dumps(config), encoding="utf-8")

    importer.main([str(source), str(destination), "--update-existing"])
    model["options"]["extraBody"]["flag"] = True
    source.write_text(json.dumps(config), encoding="utf-8")
    importer.main([str(source), str(destination), "--update-existing"])

    saved = yaml.safe_load(destination.read_text(encoding="utf-8"))
    flag = saved["presets"]["compat"]["Friendly - Model"]["extra_body"]["flag"]
    assert flag is True


def test_stored_credential_without_effective_backend_is_rejected():
    source = _source()
    source["enabled_providers"] = ["compat"]

    with pytest.raises(ValueError, match="stored credentials"):
        _update_config(source, {}, stored_credentials={"compat"})


def test_cookie_header_is_rejected_as_a_credential():
    source = _source()
    source["enabled_providers"] = ["compat"]
    model = source["provider"]["compat"]["models"]["vendor/model"]
    model["options"] = {"extraBody": {"headers": {"Cookie": "session=canary"}}}

    with pytest.raises(ValueError):
        _update_config(source, _destination())


def test_custom_variation_is_checked_against_imported_base_shape():
    destination = _destination()
    destination["presets"]["compat"]["Friendly - Model"] = {
        "model": "vendor/model",
        "extra_body": {"routing": {"mode": "normal"}},
        "variation_groups": {"request": {"fast": {"extra_body.routing.mode": "fast"}}},
    }
    source = _source()
    source["enabled_providers"] = ["compat"]
    model = source["provider"]["compat"]["models"]["vendor/model"]
    model["options"] = {"extraBody": {"routing": False}}

    with pytest.raises(ValueError, match="no longer valid"):
        _update_config(source, destination)


def test_empty_raw_body_key_uses_a_valid_parent_patch():
    source = _source()
    source["enabled_providers"] = ["compat"]
    model = source["provider"]["compat"]["models"]["vendor/model"]
    model["options"] = {"extraBody": {"keep": 1}}
    model["variants"] = {"empty": {"extraBody": {"": 2}}}

    merged, _, _, _ = _update_config(source, _destination())
    preset = merged["presets"]["compat"]["Friendly - Model"]
    groups = preset["variation_groups"]
    check_variation_groups(groups)
    base = {key: value for key, value in preset.items() if key != "variation_groups"}
    converted = apply_patch_map(base, groups["variant"]["empty"])

    assert converted["extra_body"] == {"keep": 1, "": 2}


def test_main_holds_profile_lock_during_write(tmp_path, monkeypatch):
    source = tmp_path / "opencode.json"
    destination = tmp_path / "llm_profiles.yaml"
    config = _source()
    config["enabled_providers"] = ["compat"]
    source.write_text(json.dumps(config), encoding="utf-8")
    original_write = importer._write_yaml

    def check_locked(path, data):
        contender = FileLock(path.with_suffix(".yaml.lock"))
        try:
            with pytest.raises(FileLockBusy):
                contender.acquire()
        finally:
            contender.release()
        return original_write(path, data)

    monkeypatch.setattr(importer, "_write_yaml", check_locked)

    assert importer.main([str(source), str(destination), "--update-existing"]) == 0


def test_stored_key_env_without_effective_backend_is_rejected():
    source = _source()
    source["enabled_providers"] = ["compat"]
    source["provider"]["compat"]["options"]["apiKey"] = "{env:SHARED_TOKEN}"

    with pytest.raises(ValueError, match="stored credentials"):
        _update_config(source, {}, stored_credentials={"SHARED_TOKEN"})


def test_custom_backend_fields_are_preserved():
    destination = _destination()
    destination["backends"]["compat"] = {
        "backend_type": "openai",
        "base_url": "https://example.test/compat",
        "annotation": {"owner": "platform"},
    }
    source = _source()
    source["enabled_providers"] = ["compat"]

    merged, _, _, _ = _update_config(source, destination)

    assert merged["backends"]["compat"]["annotation"] == {"owner": "platform"}


def test_model_provider_override_is_rejected_when_transport_differs():
    source = _source()
    source["enabled_providers"] = ["compat"]
    model = source["provider"]["compat"]["models"]["vendor/model"]
    model["provider"] = {"npm": "@ai-sdk/anthropic"}

    with pytest.raises(ValueError, match="provider.npm"):
        _update_config(source, _destination())


def test_templated_port_is_allowed():
    source = _source()
    source["enabled_providers"] = ["compat"]
    source["provider"]["compat"]["options"][
        "baseURL"
    ] = "https://gateway.example:{env:PORT}/v1"

    merged, _, _, _ = _update_config(source, {})

    assert merged["backends"]["compat"]["base_url"] == (
        "https://gateway.example:${PORT}/v1"
    )


def test_dry_run_lists_entry_field_and_variation_changes(tmp_path, capsys):
    source = tmp_path / "opencode.json"
    destination = tmp_path / "llm_profiles.yaml"
    config = _source()
    config["enabled_providers"] = ["compat"]
    config["provider"]["compat"]["models"]["new-model"] = {"name": "New"}
    source.write_text(json.dumps(config), encoding="utf-8")
    existing = _destination()
    existing["backends"]["compat"] = {
        "backend_type": "openai",
        "base_url": "https://example.test/compat",
        "provider_name": "Old",
    }
    existing["presets"]["compat"]["Friendly - Model"] = {
        "model": "vendor/model",
        "max_context": 100,
        "extra_body": {"reasoning_effort": "high"},
        "variation_groups": {
            "reasoning": {
                "low": {"extra_body.reasoning_effort": "max"},
                "stale": {},
            }
        },
    }
    destination.write_text(yaml.safe_dump(existing), encoding="utf-8")

    assert (
        importer.main([str(source), str(destination), "--dry-run", "--update-existing"])
        == 0
    )
    output = capsys.readouterr().out

    assert "Would import 1 backends and 2 presets" in output
    assert "UPDATE backend compat" in output
    assert 'provider_name: "Old" -> "Compatible"' in output
    assert "UPDATE preset compat/Friendly - Model" in output
    assert "max_context: 100 -> 100000" in output
    assert "variation_groups.reasoning.high: added" in output
    assert "variation_groups.reasoning.low:" in output
    assert "variation_groups.reasoning.stale: removed" in output
    assert "ADD preset compat/New" in output
    assert 'model: "new-model"' in output
    assert "preset compat/Custom" not in output

    assert importer.main([str(source), str(destination), "--update-existing"]) == 0
    capsys.readouterr()
    assert (
        importer.main([str(source), str(destination), "--dry-run", "--update-existing"])
        == 0
    )
    unchanged = capsys.readouterr().out
    assert "UNCHANGED backend compat" in unchanged
    assert "UNCHANGED preset compat/Friendly - Model" in unchanged
    assert "ADD " not in unchanged
    assert "UPDATE " not in unchanged


def test_dry_run_redacts_sensitive_old_values(tmp_path, capsys):
    source = tmp_path / "opencode.json"
    destination = tmp_path / "llm_profiles.yaml"
    config = _source()
    config["enabled_providers"] = ["compat"]
    model = config["provider"]["compat"]["models"]["vendor/model"]
    model["options"] = {"extraBody": {"headers": False}}
    model["variants"] = {}
    source.write_text(json.dumps(config), encoding="utf-8")
    existing = _destination()
    existing["backends"]["compat"] = {
        "backend_type": "openai",
        "base_url": "https://example.test/compat",
        "provider_name": "Compatible",
    }
    existing["presets"]["compat"]["Friendly - Model"]["extra_body"] = {
        "headers": {"Authorization": "old-secret-canary"}
    }
    destination.write_text(yaml.safe_dump(existing), encoding="utf-8")

    assert (
        importer.main([str(source), str(destination), "--dry-run", "--update-existing"])
        == 0
    )
    output = capsys.readouterr().out

    assert "old-secret-canary" not in output
    assert "extra_body.headers: <redacted> -> false" in output


def test_dry_run_redacts_credentials_nested_in_lists(tmp_path, capsys):
    source = tmp_path / "opencode.json"
    destination = tmp_path / "llm_profiles.yaml"
    config = _source()
    config["enabled_providers"] = ["compat"]
    model = config["provider"]["compat"]["models"]["vendor/model"]
    model["options"] = {"extraBody": {"urls": []}}
    model["variants"] = {}
    source.write_text(json.dumps(config), encoding="utf-8")
    existing = _destination()
    existing["backends"]["compat"] = {
        "backend_type": "openai",
        "base_url": "https://example.test/compat",
        "provider_name": "Compatible",
    }
    existing["presets"]["compat"]["Friendly - Model"]["extra_body"] = {
        "urls": ["https://user:list-secret-canary@example.test"]
    }
    destination.write_text(yaml.safe_dump(existing), encoding="utf-8")

    assert (
        importer.main([str(source), str(destination), "--dry-run", "--update-existing"])
        == 0
    )
    output = capsys.readouterr().out

    assert "list-secret-canary" not in output
    assert "extra_body.urls: <redacted> -> []" in output


def test_dry_run_reports_nested_variation_key_and_whole_group_removal(tmp_path, capsys):
    source = tmp_path / "opencode.json"
    destination = tmp_path / "llm_profiles.yaml"
    config = _source()
    config["enabled_providers"] = ["compat"]
    model = config["provider"]["compat"]["models"]["vendor/model"]
    model["options"] = {"extraBody": {"variation_groups": {"mode": "new"}}}
    model["variants"] = {}
    source.write_text(json.dumps(config), encoding="utf-8")
    existing = _destination()
    existing["backends"]["compat"] = {
        "backend_type": "openai",
        "base_url": "https://example.test/compat",
        "provider_name": "Compatible",
    }
    existing["presets"]["compat"]["Friendly - Model"].update(
        {
            "extra_body": {"variation_groups": {"mode": "old"}},
            "variation_groups": {"reasoning": {"low": {}, "high": {}}},
        }
    )
    destination.write_text(yaml.safe_dump(existing), encoding="utf-8")

    assert (
        importer.main([str(source), str(destination), "--dry-run", "--update-existing"])
        == 0
    )
    output = capsys.readouterr().out

    assert 'extra_body.variation_groups.mode: "old" -> "new"' in output
    assert "variation_groups.reasoning: removed (high, low)" in output


def test_add_only_default_preserves_hand_edits_and_adds_missing(tmp_path, capsys):
    source = tmp_path / "opencode.json"
    destination = tmp_path / "llm_profiles.yaml"
    config = _source()
    config["enabled_providers"] = ["compat"]
    config["provider"]["compat"]["models"]["new-model"] = {"name": "New"}
    source.write_text(json.dumps(config), encoding="utf-8")
    existing = _destination()
    existing["backends"]["compat"] = {
        "backend_type": "openai",
        "base_url": "https://example.test/compat",
        "api_key_env": "COMPAT_TOKEN",
        "provider_name": "Hand edited",
        "annotation": {"keep": True},
    }
    existing["presets"]["compat"]["Friendly - Model"].update(
        {"max_context": 100, "extra_body": {"custom": "keep"}}
    )
    destination.write_text(yaml.safe_dump(existing), encoding="utf-8")

    assert importer.main([str(source), str(destination), "--dry-run"]) == 0
    output = capsys.readouterr().out
    assert "Would add 0 backends and 1 presets" in output
    assert "UNCHANGED backend compat" in output
    assert "UNCHANGED preset compat/Friendly - Model" in output
    assert "ADD preset compat/New" in output
    assert "UPDATE " not in output

    assert importer.main([str(source), str(destination)]) == 0
    saved = yaml.safe_load(destination.read_text(encoding="utf-8"))
    assert saved["backends"]["compat"] == existing["backends"]["compat"]
    assert (
        saved["presets"]["compat"]["Friendly - Model"]
        == existing["presets"]["compat"]["Friendly - Model"]
    )
    assert saved["presets"]["compat"]["New"]["model"] == "new-model"


def test_add_only_keeps_models_on_the_source_provider_id():
    source = _source()
    source["enabled_providers"] = ["claude"]
    source["provider"]["claude"]["models"]["claude-new"] = {"name": "New Claude"}
    destination = {
        "version": 3,
        "backends": {
            "manual-anthropic": {
                "backend_type": "anthropic",
                "base_url": "https://example.test/anthropic",
                "provider_name": "Hand edited",
            }
        },
        "presets": {
            "manual-anthropic": {
                "Claude custom": {"model": "claude-x", "max_output": 123}
            }
        },
    }

    merged, backends, presets, _ = importer.import_config(source, destination)

    assert (backends, presets) == (1, 2)
    assert merged["backends"]["claude"]["base_url"] == "https://example.test/anthropic"
    assert (
        merged["backends"]["manual-anthropic"]
        == destination["backends"]["manual-anthropic"]
    )
    assert (
        merged["presets"]["manual-anthropic"]
        == destination["presets"]["manual-anthropic"]
    )
    assert merged["presets"]["claude"]["New Claude"]["model"] == "claude-new"


@pytest.mark.parametrize("order", ["AB", "BA", "B"])
def test_shared_model_aliases_skip_by_id_but_update_by_name(order):
    source = _source()
    source["enabled_providers"] = ["compat"]
    models = source["provider"]["compat"]["models"] = {
        name: {"id": "shared", "options": {"temperature": value}}
        for name, value in [("A", 0.2), ("B", 0.9)]
    }
    first, _, count, _ = importer.import_config(source, {})
    assert count == 2
    assert importer.import_config(source, first)[0] == first
    first["presets"]["compat"].pop("B")
    first["presets"]["compat"]["A"]["temperature"] = 0.5
    source["provider"]["compat"]["models"] = {key: models[key] for key in order}

    skipped, _, count, _ = importer.import_config(source, first)
    assert count == 0
    assert skipped == first
    updated, _, count, _ = _update_config(source, first)
    assert count == len(order)
    presets = updated["presets"]["compat"]
    assert presets["A"]["temperature"] == (0.2 if "A" in order else 0.5)
    assert presets["B"]["temperature"] == 0.9
    assert _update_config(source, updated)[0] == updated


def test_add_only_model_name_collision_does_not_block_siblings():
    source = _source()
    source["enabled_providers"] = ["compat"]
    source["provider"]["compat"]["models"]["new-model"] = {"name": "New"}
    source["provider"]["compat"]["models"]["vendor/model"]["name"] = "Friendly - Model"
    destination = _destination()
    destination["backends"]["compat"] = {
        "backend_type": "openai",
        "base_url": "https://example.test/compat",
        "api_key_env": "COMPAT_TOKEN",
    }
    destination["presets"]["compat"]["Friendly - Model"]["model"] = "hand-edited"

    merged, _, count, _ = importer.import_config(source, destination)

    assert count == 2
    assert merged["presets"]["compat"]["Friendly - Model"]["model"] == "hand-edited"
    assert (
        merged["presets"]["compat"]["Friendly - Model (vendor-model)"]["model"]
        == "vendor/model"
    )
    assert merged["presets"]["compat"]["New"]["model"] == "new-model"


def test_add_only_does_not_coalesce_new_providers_with_shared_urls():
    source = _source()
    source["enabled_providers"] = ["compat", "compat-two"]
    second = json.loads(json.dumps(source["provider"]["compat"]))
    second["options"]["apiKey"] = "{env:OTHER_TOKEN}"
    source["provider"]["compat-two"] = second

    merged, backends, _, _ = importer.import_config(source, {})

    assert backends == 2
    assert set(merged["backends"]) == {"compat", "compat-two"}
    assert merged["backends"]["compat"]["api_key_env"] == "COMPAT_TOKEN"
    assert merged["backends"]["compat-two"]["api_key_env"] == "OTHER_TOKEN"
    assert "Friendly - Model" in merged["presets"]["compat"]
    assert "Friendly - Model" in merged["presets"]["compat-two"]


@pytest.mark.parametrize(
    "binding", [{}, {"api_key_env": "OTHER_TOKEN"}, {"api_key_env": "COMPAT_TOKEN"}]
)
def test_add_only_preserves_explicit_binding_when_endpoint_matches(binding):
    source = _source()
    source["enabled_providers"] = ["compat"]
    existing = {
        "backend_type": "openai",
        "base_url": "https://example.test/compat",
        **binding,
    }
    merged, _, _, _ = importer.import_config(
        source, {}, effective_backends={"other": existing}
    )

    assert merged["backends"]["compat"]["api_key_env"] == "COMPAT_TOKEN"
    assert merged["presets"]["compat"]["Friendly - Model"]["model"] == "vendor/model"
    assert "other" not in merged["presets"]


def test_provider_id_is_stable_across_add_and_update():
    source = _source()
    source["enabled_providers"] = ["compat"]
    destination = {
        "backends": {
            "manual": {
                "backend_type": "openai",
                "base_url": "https://example.test/compat",
                "api_key_env": "COMPAT_TOKEN",
                "api_dialect": "opencode-go",
            }
        },
        "presets": {"manual": {}},
    }

    merged, backends, count, _ = importer.import_config(source, destination)

    assert (backends, count) == (1, 1)
    assert "api_dialect" not in merged["backends"]["compat"]
    source["provider"]["compat"]["models"]["vendor/model"]["options"][
        "temperature"
    ] = 0.9
    assert importer.import_config(source, merged)[0] == merged
    updated, _, _, _ = _update_config(source, merged)
    assert updated["presets"]["compat"]["Friendly - Model"]["temperature"] == 0.9
    assert updated["presets"]["manual"] == {}
    assert updated["backends"]["manual"] == destination["backends"]["manual"]
    assert _update_config(source, updated)[0] == updated
    assert importer.import_config(source, updated)[0] == updated


def test_add_only_reports_each_provider_id_in_dry_run(tmp_path, capsys):
    source = tmp_path / "opencode.json"
    destination = tmp_path / "llm_profiles.yaml"
    config = _source()
    config["enabled_providers"] = ["compat", "compat-two"]
    config["provider"]["compat-two"] = json.loads(
        json.dumps(config["provider"]["compat"])
    )
    source.write_text(json.dumps(config), encoding="utf-8")
    destination.write_text(
        yaml.safe_dump(
            {
                "backends": {
                    "manual": {
                        "backend_type": "openai",
                        "base_url": "https://example.test/compat",
                        "api_key_env": "COMPAT_TOKEN",
                    }
                },
                "presets": {"manual": {}},
            }
        ),
        encoding="utf-8",
    )

    assert importer.main([str(source), str(destination), "--dry-run"]) == 0
    output = capsys.readouterr().out

    assert "Would add 2 backends and 2 presets" in output
    for key in config["enabled_providers"]:
        assert f"ADD backend {key}" in output
        assert f"ADD preset {key}/Friendly - Model" in output
    assert importer.main([str(source), str(destination)]) == 0
    saved = yaml.safe_load(destination.read_text(encoding="utf-8"))
    assert saved["presets"]["manual"] == {}
    assert saved["presets"]["compat"] == saved["presets"]["compat-two"]


@pytest.mark.parametrize("order", ["AB", "BA"])
def test_shared_endpoint_isolates_options_and_validates_each_provider(order):
    backend = {"backend_type": "openai", "base_url": "https://example.test/v1"}
    destination = {"backends": {"manual": backend}}
    providers = {}
    for key in order:
        temp = 0.2 if key == "A" else 0.9
        providers[key] = {
            "name": "manual",
            "npm": "@ai-sdk/openai-compatible",
            "options": {"baseURL": backend["base_url"]},
            "models": {
                "m": {
                    "options": {"temperature": temp, "extraBody": {"tag": key}},
                    "variants": {"alt": {"temperature": temp / 2}},
                }
            },
        }
    source = {"provider": providers}
    merged, _, _, _ = importer.import_config(source, destination)
    assert set(merged["presets"]) == {"A", "B"}
    for key, temp in [("A", 0.2), ("B", 0.9)]:
        preset = merged["presets"][key]["m"]
        assert preset["temperature"] == temp
        assert preset["extra_body"]["tag"] == key
        assert preset["variation_groups"]["variant"]["alt"]["temperature"] == temp / 2
    providers["B"]["models"]["m"]["options"]["temperature"] = "bad"
    with pytest.raises(ValueError, match="temperature"):
        importer.import_config(source, destination)


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("base_url", "https://other.test", "endpoint"),
        ("api_key_env", "OTHER_TOKEN", "credential"),
    ],
)
def test_add_only_checks_connection_only_when_adding_models(field, value, reason):
    source = _source()
    source["enabled_providers"] = ["compat"]
    backend = {
        "backend_type": "openai",
        "base_url": "https://example.test/compat",
        "api_key_env": "COMPAT_TOKEN",
    }
    backend[field] = value
    destination = {"backends": {"compat": backend}}
    with pytest.raises(ValueError, match=reason):
        importer.import_config(source, destination)
    destination["presets"] = {"compat": {"manual": {"model": "vendor/model"}}}
    assert importer.import_config(source, destination)[1:3] == (0, 0)


def test_default_reasoning_options_override_a_later_hand_edited_base():
    source = _source()
    source["provider"]["responses"]["models"]["gpt-x"]["variants"]["high"] = {
        "reasoningEffort": "high"
    }
    source["provider"]["claude"]["models"]["claude-x"]["variants"]["high"] = {
        "effort": "high"
    }
    source["provider"]["google"]["models"]["gemini-x"]["variants"]["medium"] = {
        "thinkingConfig": {"thinkingLevel": "medium"}
    }

    merged, _, _, _ = importer.import_config(source, {})

    compat = merged["presets"]["compat"]["Friendly - Model"]
    base = {
        key: value
        for key, value in compat.items()
        if key not in {"variation_groups", "extra_body"}
    }
    base["extra_body"] = {"reasoning_effort": "low"}
    selected = apply_patch_map(base, compat["variation_groups"]["reasoning"]["high"])
    assert selected["extra_body"]["reasoning_effort"] == "high"

    responses = merged["presets"]["responses"]["gpt-x"]
    selected = apply_patch_map(
        {"reasoning_effort": "low"},
        responses["variation_groups"]["reasoning"]["high"],
    )
    assert selected["reasoning_effort"] == "high"

    claude = merged["presets"]["claude"]["claude-x"]
    selected = apply_patch_map(
        {"extra_body": {"output_config": {"effort": "low"}}},
        claude["variation_groups"]["reasoning"]["high"],
    )
    assert selected["extra_body"]["output_config"]["effort"] == "high"

    google = merged["presets"]["google"]["gemini-x"]
    selected = apply_patch_map(
        {
            "extra_body": {
                "extra_body": {"google": {"thinking_config": {"thinking_level": "LOW"}}}
            }
        },
        google["variation_groups"]["reasoning"]["medium"],
    )
    thinking = selected["extra_body"]["extra_body"]["google"]["thinking_config"]
    assert thinking["thinking_level"] == "MEDIUM"


def test_reasoning_options_pin_only_fields_declared_by_the_variant():
    source = _source()
    source["enabled_providers"] = ["compat", "claude", "google"]
    compat = source["provider"]["compat"]["models"]["vendor/model"]
    compat["variants"] = {"high": {"extra_body": {"reasoning_effort": "high"}}}
    claude = source["provider"]["claude"]["models"]["claude-x"]
    claude["variants"] = {
        "type-only": {"thinking": {"type": "enabled"}},
        "full": {"thinking": {"type": "enabled", "budgetTokens": 1000}},
    }
    google = source["provider"]["google"]["models"]["gemini-x"]
    google["variants"] = {"quiet": {"thinkingConfig": {"includeThoughts": False}}}

    merged, _, _, _ = importer.import_config(source, {})

    compat = merged["presets"]["compat"]["Friendly - Model"]
    selected = apply_patch_map(
        {"extra_body": {"reasoning_effort": "low"}},
        compat["variation_groups"]["reasoning"]["high"],
    )
    assert selected["extra_body"]["reasoning_effort"] == "high"

    claude = merged["presets"]["claude"]["claude-x"]
    base = {"extra_body": {"thinking": {"type": "adaptive", "budget_tokens": 4000}}}
    selected = apply_patch_map(
        base, claude["variation_groups"]["reasoning"]["type-only"]
    )
    assert selected["extra_body"]["thinking"] == {
        "type": "enabled",
        "budget_tokens": 4000,
    }
    selected = apply_patch_map(base, claude["variation_groups"]["reasoning"]["full"])
    assert selected["extra_body"]["thinking"] == {
        "type": "enabled",
        "budget_tokens": 1000,
    }

    google = merged["presets"]["google"]["gemini-x"]
    base = {
        "extra_body": {
            "extra_body": {
                "google": {
                    "thinking_config": {
                        "include_thoughts": True,
                        "thinking_level": "HIGH",
                    }
                }
            }
        }
    }
    selected = apply_patch_map(base, google["variation_groups"]["reasoning"]["quiet"])
    thinking = selected["extra_body"]["extra_body"]["google"]["thinking_config"]
    assert thinking == {"include_thoughts": False, "thinking_level": "HIGH"}


def test_add_only_checks_transport_only_when_adding_a_preset():
    source = _source()
    source["enabled_providers"] = ["claude"]
    source["provider"]["claude"]["models"]["claude-new"] = {"name": "New Claude"}
    destination = {
        "version": 3,
        "backends": {
            "claude": {
                "backend_type": "openai",
                "base_url": "https://example.test/openai",
            }
        },
        "presets": {"claude": {"Existing": {"model": "claude-x"}}},
    }

    with pytest.raises(ValueError, match="transport"):
        importer.import_config(source, destination)

    del source["provider"]["claude"]["models"]["claude-new"]
    merged, _, _, _ = importer.import_config(source, destination)
    assert merged == destination


def test_new_reasoning_option_preserves_later_unrelated_fields():
    source = _source()
    source["enabled_providers"] = ["compat"]
    model = source["provider"]["compat"]["models"]["vendor/model"]
    model["options"] = {}
    model["variants"] = {"high": {"reasoningEffort": "high"}}

    merged, _, _, _ = importer.import_config(source, {})
    preset = merged["presets"]["compat"]["Friendly - Model"]
    base = {"extra_body": {"custom": "keep"}}
    selected = apply_patch_map(base, preset["variation_groups"]["reasoning"]["high"])

    assert selected["extra_body"] == {
        "custom": "keep",
        "reasoning_effort": "high",
    }


def test_duplicate_yaml_key_is_rejected_without_overwrite(tmp_path):
    source = tmp_path / "opencode.json"
    destination = tmp_path / "llm_profiles.yaml"
    source.write_text(json.dumps(_source()), encoding="utf-8")
    original = b"version: 3\nversion: 2\n"
    destination.write_bytes(original)

    with pytest.raises(SystemExit) as caught:
        importer.main([str(source), str(destination), "--update-existing"])

    assert caught.value.code == 1
    assert destination.read_bytes() == original
