"""Tests for spawned child model selection."""

import subprocess
import sys

from kohakuterrarium.terrarium import child_model
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.terrarium.child_model import choose_child_model, selector_resolves


def test_child_table_scope_and_specificity(monkeypatch):
    ref = "@pkg/derived"
    base = "@pkg/base"
    user = {ref: "global", "default": "fallback"}
    monkeypatch.setattr(child_model, "get_child_models", lambda: user)
    monkeypatch.setattr(child_model, "selector_resolves", lambda selector: True)
    child = AgentConfig(
        name="kid",
        package_config_refs=[ref, base],
        child_models={"default": "grandchild"},
    )
    local = {ref: "local", "default": "caller-default"}
    choice = child_model.resolve_spawn_model(child, None, None, child_models=local)
    assert choice.selector == "local"
    assert child_model.preview_child_model(
        child, child_models=local
    ) == child_model.model_payload(choice)
    assert (
        child_model.preview_child_model(child, explicit="explicit", child_models=local)[
            "llm"
        ]
        == "explicit"
    )
    assert (
        child_model.preview_child_model(child, child_models={base: "ancestor"})["llm"]
        == "global"
    )
    child.package_config_refs = []
    assert (
        child_model.preview_child_model(child, child_models=local)["llm"]
        == "caller-default"
    )
    assert child_model.preview_child_model(child)["llm"] == "fallback"
    assert child.child_models == {"default": "grandchild"}
    assert user == {ref: "global", "default": "fallback"}


def test_invalid_table_selector_falls_back_to_caller():
    choice = choose_child_model(
        AgentConfig(name="child"),
        explicit=None,
        caller="caller",
        child_models={"default": "openai/"},
        resolves=selector_resolves,
    )
    assert choice.selector == "caller"
    assert choice.fallback_from == "openai/"
    assert choice.fallback_reason == "selector_unavailable"


def test_lifecycle_module_can_be_imported_first():
    result = subprocess.run(
        [sys.executable, "-c", "import kohakuterrarium.terrarium.tools.lifecycle"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
