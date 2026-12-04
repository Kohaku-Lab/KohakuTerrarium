"""The Lab wire record carries the selected preset's raw options and its own transport."""

import pytest

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.laboratory.profile_record import profile_record
from kohakuterrarium.laboratory.adapters.terrarium.runtime import (
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.llm.profiles.backends import load_backends, save_yaml_store
from kohakuterrarium.llm.profiles.resolve import get_profile


def test_custom_transport_and_variations_survive_the_worker_wire_record():
    groups = {"mode": {"quiet": {"temperature": 0}}}
    save_yaml_store(
        {
            "backends": {
                "team": {
                    "base_url": "https://team.example/v1",
                    "api_key_env": "TEAM_KEY",
                    "provider_name": "custom",
                    "provider_native_tools": ["image_gen"],
                    "api_dialect": "anthropic",
                }
            },
            "presets": {
                "team": {
                    "shared": {
                        "model": "ds",
                        "provider_native_tools": [],
                        "api_dialect": "generic",
                        "variation_groups": groups,
                    }
                }
            },
        }
    )
    record = profile_record("team/shared")
    assert record["model"] == "ds" and record["provider"] == "team"
    assert (
        record["api_key_env"] == "TEAM_KEY"
        and record["base_url"] == "https://team.example/v1"
    )
    assert record["variation_groups"] == groups
    assert record["backend_provider_name"] == "custom" and record[
        "backend_native_tools"
    ] == ["image_gen"]
    assert record["provider_native_tools"] == []
    assert record["api_dialect"] == "generic"
    assert record["backend_api_dialect"] == "anthropic"
    assert profile_record("other/shared") is None

    save_yaml_store({})
    TerrariumRuntimeAdapter._stash_remote_preset("team/shared", record)
    assert get_profile("team/shared@quiet").api_dialect == "generic"
    assert load_backends()["team"].api_dialect == "anthropic"


@pytest.mark.parametrize(
    "tools, expected", [({}, ["image_gen"]), ({"provider_native_tools": []}, [])]
)
def test_codex_tools_survive_the_worker_wire_record(tools, expected):
    save_yaml_store(
        {
            "backends": {
                "team": {"backend_type": "codex", "provider_name": "codex", **tools}
            },
            "presets": {"team": {"shared": {"model": "gpt-5.4"}}},
        }
    )
    record = profile_record("team/shared")
    assert record["backend_native_tools"] == expected
    save_yaml_store({})
    TerrariumRuntimeAdapter._stash_remote_preset("team/shared", record)
    assert get_profile("team/shared").backend_native_tools == expected
    assert get_profile("team/shared").selected_api_dialect is None


def test_remote_catalog_override_is_not_lost_and_respects_local_provider():
    record = {
        "model": "worker",
        "backend_type": "openai",
        "backend_api_dialect": "gemini",
    }
    TerrariumRuntimeAdapter._stash_remote_preset("qwen/worker", record)
    assert get_profile("qwen/worker").selected_api_dialect == "gemini"

    save_yaml_store({"backends": {"qwen": {"backend_type": "openai"}}})
    assert get_profile("qwen/worker").selected_api_dialect is None
    local = profile_record("qwen/worker")
    assert "api_dialect" not in local and "backend_api_dialect" not in local


def test_conflicting_local_transport_does_not_block_unrelated_presets():
    TerrariumRuntimeAdapter._stash_remote_preset(
        "team/shared", {"model": "m", "backend_type": "openai", "api_dialect": "gemini"}
    )
    save_yaml_store({"backends": {"team": {"backend_type": "anthropic"}}})
    assert get_profile("team/shared") is None
    assert get_profile("openai/gpt-5.6-sol").model == "gpt-5.6-sol"


@pytest.mark.parametrize("field", ["api_dialect", "backend_api_dialect"])
def test_invalid_remote_dialect_does_not_register_partial_profile(field):
    with pytest.raises(ConfigError, match="api_dialect"):
        TerrariumRuntimeAdapter._stash_remote_preset(
            "invalid/team",
            {"model": "m", "backend_type": "anthropic", field: "generic"},
        )
    assert "invalid" not in load_backends()
    assert get_profile("invalid/team") is None
