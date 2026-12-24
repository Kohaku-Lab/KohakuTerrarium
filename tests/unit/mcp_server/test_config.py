"""Dedicated configuration rejects fields that cannot take effect."""

import pytest
from pydantic import ValidationError

from kohakuterrarium.mcp_server.config import (
    MCPToolsConfig,
    load_config,
    load_global_config,
)


@pytest.mark.parametrize(
    "settings",
    [
        *(
            {field: "ignored"}
            for field in ("llm", "triggers", "system_prompt", "base_config", "compact")
        ),
        {"tools": [{"name": "subagent"}]},
        {"tools": [{"name": "read"}, {"name": "read"}]},
        {"tools": [{"name": "read", "doc_mode": "brief"}]},
        {"workspace": "missing"},
        {"delegation": {"target": {"kind": "terrarium", "config": "."}}},
        {"delegation": {"target": {"kind": "", "config": "."}}},
        {"delegation": {" target": {"kind": "creature", "config": "."}}},
        {"delegation": []},
        {"delegation": ["target"]},
    ],
    ids=str,
)
def test_a_setting_without_effect_is_refused(tmp_path, settings):
    with pytest.raises(ValidationError):
        MCPToolsConfig.model_validate({"workspace": tmp_path, **settings})


@pytest.mark.parametrize("loader", [load_config, load_global_config])
@pytest.mark.parametrize(
    "text, reason",
    [("tools: [\n", "Invalid MCP configuration YAML"), ("- invalid\n", "object")],
)
def test_an_unusable_file_is_a_validation_error(tmp_path, loader, text, reason):
    path = tmp_path / "broken.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=reason):
        loader(path)


@pytest.mark.parametrize("loader", [load_config, load_global_config])
def test_paths_are_relative_to_the_file(tmp_path, loader):
    path = tmp_path / "mcp.yaml"
    path.write_text(
        ("workspace: .\n" if loader is load_config else "")
        + "tools:\n  - name: read\ndelegation:\n"
        "  coder:\n    kind: creature\n    config: ./coder\n"
        "  reviewer:\n    kind: subagent\n    config: '@pack/reviewer.yaml'\n",
        encoding="utf-8",
    )
    config = loader(path)
    assert [t.name for t in config.tools] == ["read"]
    assert config.delegation["coder"].config == str(tmp_path / "coder")
    assert config.delegation["reviewer"].config == "@pack/reviewer.yaml"
    if loader is load_config:
        assert config.workspace == tmp_path
