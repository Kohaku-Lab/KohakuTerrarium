"""Unit tests for :mod:`kohakuterrarium.core.config.load`."""

import pytest

from kohakuterrarium.bootstrap.triggers import create_trigger
from kohakuterrarium.errors import (
    ConfigError,
    ConfigNotFoundError,
    PackageNotInstalledError,
)
from kohakuterrarium.core.config import load as cfg_mod
from kohakuterrarium.packages import locations as loc_mod
from kohakuterrarium.core.config.load import (
    _construct_agent_config,
    _find_config_file,
    _load_base_config_data,
    _load_config_file,
    _load_json,
    _load_prompt_chain,
    _load_toml,
    _load_yaml,
    _parse_input_config,
    _parse_output_config,
    _parse_output_config_item,
    parse_subagent_config,
    _parse_tool_config,
    _parse_trigger_config,
    _render_prompt_context,
    _resolve_base_config_path,
    _resolve_inheritance,
    build_agent_config,
    load_agent_config,
)
from kohakuterrarium.core.config.serde import pack_agent_config, unpack_agent_config
from kohakuterrarium.core.config.types import (
    SubAgentConfigItem,
    AgentConfig,
    InputConfig,
    SpawnConfig,
)

# ── file loaders ─────────────────────────────────────────────────


def test_model_overrides_round_trip(tmp_path):
    base = tmp_path / "base"
    base.mkdir()
    (base / "config.yaml").write_text(
        "subagent_models: {explore: fast, critic: slow}\nchild_models: {default: fast}\n"
    )
    (tmp_path / "config.yaml").write_text(
        'base_config: ./base\nsubagent_models: {explore: local}\nchild_models: {"@pkg/worker": strong}\n'
    )
    config = unpack_agent_config(pack_agent_config(load_agent_config(tmp_path)))
    assert config.subagent_models == {"explore": "local", "critic": "slow"}
    assert config.child_models == {"default": "fast", "@pkg/worker": "strong"}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("name: a\n", True),
        ("name: a\nbackground_jobs: false\n", False),
        ("name: a\ncontroller: {background_jobs: false}\n", False),
        (
            "name: a\nbackground_jobs: false\ncontroller: {background_jobs: true}\n",
            True,
        ),
    ],
)
def test_background_jobs_is_read_and_survives_packing(tmp_path, text, expected):
    (tmp_path / "config.yaml").write_text(text)
    config = load_agent_config(tmp_path)
    assert config.background_jobs is expected
    assert unpack_agent_config(pack_agent_config(config)).background_jobs is expected


@pytest.mark.parametrize("field", ["subagent_models", "child_models"])
@pytest.mark.parametrize("value", [[], {"worker": {}}, {"default": " "}, {1: "fast"}])
def test_invalid_model_map(tmp_path, field, value):
    with pytest.raises(ConfigError, match=field):
        _construct_agent_config({field: value}, tmp_path)


@pytest.mark.parametrize("field", ["subagent_models", "child_models"])
def test_duplicate_model_key_after_trimming(tmp_path, field):
    with pytest.raises(ConfigError, match=rf"{field}.*worker"):
        _construct_agent_config(
            {field: {"worker": "fast", " worker ": "slow"}}, tmp_path
        )


class TestFileLoaders:
    def test_load_yaml(self, tmp_path):
        p = tmp_path / "x.yaml"
        p.write_text("a: 1\nb: hello\n")
        assert _load_yaml(p) == {"a": 1, "b": "hello"}

    def test_load_yaml_empty(self, tmp_path):
        p = tmp_path / "x.yaml"
        p.write_text("")
        assert _load_yaml(p) == {}

    def test_load_json(self, tmp_path):
        p = tmp_path / "x.json"
        p.write_text('{"k": 2}')
        assert _load_json(p) == {"k": 2}

    def test_load_toml(self, tmp_path):
        p = tmp_path / "x.toml"
        p.write_text('key = "val"\n')
        assert _load_toml(p) == {"key": "val"}


class TestFindConfigFile:
    def test_yaml_found(self, tmp_path):
        (tmp_path / "config.yaml").write_text("name: x")
        assert _find_config_file(tmp_path) == tmp_path / "config.yaml"

    def test_yml_found(self, tmp_path):
        (tmp_path / "config.yml").write_text("name: y")
        assert _find_config_file(tmp_path) == tmp_path / "config.yml"

    def test_json_found(self, tmp_path):
        (tmp_path / "config.json").write_text("{}")
        assert _find_config_file(tmp_path) == tmp_path / "config.json"

    def test_toml_found(self, tmp_path):
        (tmp_path / "config.toml").write_text("name = 'z'")
        assert _find_config_file(tmp_path) == tmp_path / "config.toml"

    def test_none_when_missing(self, tmp_path):
        assert _find_config_file(tmp_path) is None

    def test_yaml_wins_priority(self, tmp_path):
        (tmp_path / "config.yaml").write_text("a: 1")
        (tmp_path / "config.json").write_text("{}")
        assert _find_config_file(tmp_path).name == "config.yaml"


class TestLoadConfigFile:
    def test_yaml(self, tmp_path):
        p = tmp_path / "config.yaml"
        p.write_text("a: 1")
        assert _load_config_file(p) == {"a": 1}

    def test_yml(self, tmp_path):
        p = tmp_path / "config.yml"
        p.write_text("a: 2")
        assert _load_config_file(p) == {"a": 2}

    def test_json(self, tmp_path):
        p = tmp_path / "config.json"
        p.write_text('{"a": 3}')
        assert _load_config_file(p) == {"a": 3}

    def test_toml(self, tmp_path):
        p = tmp_path / "config.toml"
        p.write_text('a = "v"')
        assert _load_config_file(p) == {"a": "v"}

    def test_unsupported_format(self, tmp_path):
        p = tmp_path / "config.xml"
        p.write_text("<root/>")
        with pytest.raises(ValueError, match="Unsupported"):
            _load_config_file(p)


# ── _resolve_base_config_path ────────────────────────────────────


class TestResolveBaseConfigPath:
    def test_package_reference(self, monkeypatch, tmp_path):
        target = tmp_path / "pkg-target"
        target.mkdir()

        def fake_resolve(ref):
            return target

        monkeypatch.setattr(cfg_mod, "resolve_package_path", fake_resolve)
        assert _resolve_base_config_path("@pkg/path", tmp_path) == target

    def test_package_reference_with_quotes(self, monkeypatch, tmp_path):
        target = tmp_path / "x"
        target.mkdir()
        monkeypatch.setattr(cfg_mod, "resolve_package_path", lambda r: target)
        assert _resolve_base_config_path('"@pkg/x"', tmp_path) == target

    def test_package_reference_failure_returns_none(self, monkeypatch, tmp_path):
        def fail(ref):
            raise FileNotFoundError("nope")

        monkeypatch.setattr(cfg_mod, "resolve_package_path", fail)
        assert _resolve_base_config_path("@pkg/x", tmp_path) is None

    def test_creatures_path_resolves_via_walking_up(self, tmp_path):
        # /root/creatures/base and child is /root/sub/child
        creatures_dir = tmp_path / "creatures" / "base"
        creatures_dir.mkdir(parents=True)
        child_dir = tmp_path / "sub" / "child"
        child_dir.mkdir(parents=True)
        out = _resolve_base_config_path("creatures/base", child_dir)
        assert out == creatures_dir

    def test_creatures_path_not_found(self, tmp_path):
        child_dir = tmp_path / "x" / "y"
        child_dir.mkdir(parents=True)
        # No creatures/ directory anywhere up the tree.
        assert _resolve_base_config_path("creatures/base", child_dir) is None

    def test_relative_to_child_dir(self, tmp_path):
        sibling = tmp_path / "sibling"
        sibling.mkdir()
        child = tmp_path / "child"
        child.mkdir()
        out = _resolve_base_config_path("../sibling", child)
        assert out == sibling.resolve()

    def test_relative_missing_returns_none(self, tmp_path):
        child = tmp_path / "child"
        child.mkdir()
        assert _resolve_base_config_path("../nope", child) is None


# ── _parse_*_config ──────────────────────────────────────────────


class TestParseInputConfig:
    def test_none_returns_default(self):
        c = _parse_input_config(None)
        assert isinstance(c, InputConfig)
        assert c.type == "cli"

    def test_full_fields(self):
        data = {
            "type": "custom",
            "module": "./input.py",
            "class": "MyInput",
            "prompt": "$ ",
            "custom_field": "x",
        }
        c = _parse_input_config(data)
        assert c.type == "custom"
        assert c.module == "./input.py"
        assert c.class_name == "MyInput"
        assert c.prompt == "$ "
        # Reserved keys excluded; extra keys land in options.
        assert c.options == {"custom_field": "x"}


class TestParseTriggerConfig:
    def test_minimal(self):
        c = _parse_trigger_config({"type": "timer"})
        assert c.type == "timer"
        assert c.options == {}

    def test_all_fields(self):
        c = _parse_trigger_config(
            {
                "type": "timer",
                "module": "m.py",
                "class": "C",
                "prompt": "p",
                "name": "tick",
                "interval": 5,
            }
        )
        assert c.name == "tick"
        assert c.options == {"interval": 5}


TIMER = {"type": "timer", "prompt": "p"}


@pytest.mark.parametrize(
    "written", [{"interval": 300}, {"options": {"interval": 300}}], ids=["beside", "in"]
)
def test_a_timer_fires_at_the_interval_that_is_written(tmp_path, written):
    config = build_agent_config({"triggers": [{**TIMER, **written}]}, tmp_path)
    assert create_trigger(config.triggers[0], None, None).interval == 300


OUT = {"module": "./m.py", "class": "M"}


@pytest.mark.parametrize(
    "config, read",
    [
        ({"input": {"type": "custom", **OUT}}, lambda c: c.input),
        ({"output": {"type": "custom", **OUT}}, lambda c: c.output),
        (
            {"output": {"named_outputs": {"log": {"type": "custom", **OUT}}}},
            lambda c: c.output.named_outputs["log"],
        ),
        ({"tools": [{"name": "t", "type": "custom", **OUT}]}, lambda c: c.tools[0]),
        ({"triggers": [{"type": "custom", **OUT}]}, lambda c: c.triggers[0]),
    ],
    ids=["input", "output", "named output", "tool", "trigger"],
)
def test_a_module_gets_what_stands_in_its_options(tmp_path, config, read):
    entry = read(build_agent_config(config, tmp_path))
    assert entry.options == {}

    def fill(part):
        if isinstance(part, list):
            return [fill(one) for one in part]
        if "module" in part:
            return {**part, "path": "beside", "options": {"path": "in", "type": "own"}}
        return {key: fill(value) for key, value in part.items()}

    entry = read(build_agent_config({k: fill(v) for k, v in config.items()}, tmp_path))
    assert entry.options == {"path": "beside", "type": "own"}
    assert entry.type == "custom"


class TestParseToolConfig:
    def test_all_fields(self):
        c = _parse_tool_config(
            {
                "name": "bash",
                "type": "custom",
                "module": "x.py",
                "class": "X",
                "doc": "doc.md",
                "extra": True,
            }
        )
        assert c.name == "bash"
        assert c.options == {"extra": True}


class TestParseOutputConfig:
    def test_none_default(self):
        c = _parse_output_config(None)
        assert c.type == "stdout"

    def test_named_outputs(self):
        c = _parse_output_config(
            {
                "type": "tts",
                "named_outputs": {"discord": {"type": "discord", "channel_id": "123"}},
            }
        )
        assert "discord" in c.named_outputs
        assert c.named_outputs["discord"].type == "discord"

    def test_item_options_captured(self):
        item = _parse_output_config_item({"type": "tts", "voice": "v1"})
        assert item.options == {"voice": "v1"}


class TestParseSubagentConfig:
    def test_string_shorthand(self):
        c = parse_subagent_config("explore")
        assert c.name == "explore"
        assert c.type == "builtin"

    def test_dict_form(self):
        c = parse_subagent_config(
            {
                "name": "custom",
                "type": "custom",
                "module": "m.py",
                "config": "CFG",
                "tools": ["bash"],
                "can_modify": True,
                "interactive": True,
                "output_to": "external",
            }
        )
        assert c.config_name == "CFG"
        assert c.tools == ["bash"]
        assert c.can_modify is True
        # Extra fields land in options.
        assert c.options == {"output_to": "external"}


# ── _construct_agent_config ──────────────────────────────────────


def test_a_name_alone_stands_for_the_entry_in_every_list(tmp_path):
    """The child's entry replaces the base's, however either is written."""
    (tmp_path / "base").mkdir()
    (tmp_path / "base" / "config.yaml").write_text(
        "tools: [read, {name: bash, timeout: 5}]\nsubagents: [explore]\nplugins: [goal]"
    )
    (tmp_path / "config.yaml").write_text(
        "base_config: base\ntools: [bash, write]\nplugins: [{name: goal, enabled: false}]"
    )
    config = load_agent_config(tmp_path)
    assert [(t.name, t.type, t.options) for t in config.tools] == [
        ("read", "builtin", {}),
        ("bash", "builtin", {}),
        ("write", "builtin", {}),
    ]
    assert [s.name for s in config.subagents] == ["explore"]
    assert config.plugins == [{"name": "goal", "enabled": False}]


class TestConstructAgentConfig:
    def test_minimal(self, tmp_path):
        c = _construct_agent_config({}, tmp_path)
        assert isinstance(c, AgentConfig)
        # Defaults applied.
        assert c.name == tmp_path.name
        assert c.version == "1.0"
        assert c.temperature == 0.7
        assert c.mcp_tool_listing == "compact"

    def test_mcp_tool_listing_accepts_compact_and_full(self, tmp_path):
        full = _construct_agent_config({"mcp_tool_listing": "full"}, tmp_path)
        assert full.mcp_tool_listing == "full"
        compact = _construct_agent_config({"mcp_tool_listing": "compact"}, tmp_path)
        assert compact.mcp_tool_listing == "compact"
        controller = _construct_agent_config(
            {"controller": {"mcp_tool_listing": "full"}}, tmp_path
        )
        assert controller.mcp_tool_listing == "full"

    def test_invalid_mcp_tool_listing_raises(self, tmp_path):
        with pytest.raises(ConfigError, match="mcp_tool_listing.*compact.*full"):
            _construct_agent_config({"mcp_tool_listing": "verbose"}, tmp_path)

    def test_controller_data_wins_over_top_level(self, tmp_path):
        c = _construct_agent_config(
            {
                "controller": {"temperature": 0.5, "model": "gpt-4"},
                "temperature": 0.9,
                "model": "gpt-3",
            },
            tmp_path,
        )
        # controller.* wins.
        assert c.temperature == 0.5
        assert c.model == "gpt-4"

    def test_lists_and_dicts_passed_through(self, tmp_path):
        c = _construct_agent_config(
            {
                "name": "a",
                "tools": [{"name": "bash"}],
                "subagents": ["explore"],
                "triggers": [{"type": "timer"}],
                "mcp_servers": [{"name": "fs"}],
                "plugins": [{"name": "budget"}],
                "memory": {"backend": "model2vec"},
                "framework_hint_overrides": {"x": "y"},
                "skills": ["s1"],
                "default_plugins": ["auto-compact"],
            },
            tmp_path,
        )
        assert c.tools[0].name == "bash"
        assert c.subagents[0].name == "explore"
        assert c.triggers[0].type == "timer"
        assert c.mcp_servers == [{"name": "fs"}]
        assert c.plugins == [{"name": "budget"}]
        assert c.memory == {"backend": "model2vec"}
        assert c.framework_hint_overrides == {"x": "y"}
        assert c.skills == ["s1"]
        assert c.default_plugins == ["auto-compact"]

    def test_framework_hints_legacy_alias(self, tmp_path):
        c = _construct_agent_config(
            {"framework_hints": {"a": "b"}},
            tmp_path,
        )
        assert c.framework_hint_overrides == {"a": "b"}


# ── load_agent_config / build_agent_config ───────────────────────


class TestLoadAgentConfig:
    def test_loads_from_folder(self, tmp_path):
        (tmp_path / "config.yaml").write_text("name: x\ntemperature: 0.1\n")
        c = load_agent_config(tmp_path)
        assert c.name == "x"
        assert c.temperature == 0.1
        assert c.agent_path == tmp_path

    def test_loads_from_file_directly(self, tmp_path):
        f = tmp_path / "config.yaml"
        f.write_text("name: x\n")
        c = load_agent_config(f)
        assert c.name == "x"
        # Parent used as agent folder.
        assert c.agent_path == tmp_path

    def test_missing_path_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            load_agent_config(tmp_path / "ghost")

    def test_no_config_in_folder(self, tmp_path):
        with pytest.raises(FileNotFoundError, match="No config file"):
            load_agent_config(tmp_path)

    def test_orphan_tool_call_sanitizing_follows_the_yaml_setting(self, tmp_path):
        (tmp_path / "config.yaml").write_text("name: x\n")
        assert load_agent_config(tmp_path).sanitize_orphan_tool_calls is True

        (tmp_path / "config.yaml").write_text(
            "name: x\nsanitize_orphan_tool_calls: false\n"
        )
        assert load_agent_config(tmp_path).sanitize_orphan_tool_calls is False

    def test_removed_sub_agent_depth_key_is_ignored(self, tmp_path):
        (tmp_path / "config.yaml").write_text("name: x\nmax_subagent_depth: 2\n")
        c = load_agent_config(tmp_path)
        assert c.name == "x"
        assert not hasattr(c, "max_subagent_depth")

    def test_numeric_variation_selections_load_as_text(self, tmp_path):
        (tmp_path / "config.yaml").write_text(
            "name: x\ncontroller:\n  variation_selections:\n"
            "    context: 500000\n    reasoning: high\n"
        )
        c = load_agent_config(tmp_path)
        assert c.variation_selections == {"context": "500000", "reasoning": "high"}

    def test_env_interpolation(self, tmp_path, monkeypatch):
        monkeypatch.setenv("MY_MODEL", "gpt-7")
        (tmp_path / "config.yaml").write_text("name: a\nmodel: ${MY_MODEL}\n")
        c = load_agent_config(tmp_path)
        assert c.model == "gpt-7"

    # -- @pkg chokepoint resolution (E1) ------------------------------

    def test_loads_from_package_ref(self, tmp_path, monkeypatch):
        # ``@pkg/...`` resolves HERE, at the chokepoint — every entry
        # point (engine.add_creature, Agent.build, compose) inherits it.
        pkg_root = tmp_path / "packages" / "biome"
        agent_dir = pkg_root / "creatures" / "swe"
        agent_dir.mkdir(parents=True)
        (agent_dir / "config.yaml").write_text("name: swe\n")
        monkeypatch.setattr(loc_mod, "PACKAGES_DIR", tmp_path / "packages")
        c = load_agent_config("@biome/creatures/swe")
        assert c.name == "swe"
        assert c.agent_path == agent_dir.resolve()

    def test_package_ref_uninstalled_raises_typed(self, tmp_path, monkeypatch):
        monkeypatch.setattr(loc_mod, "PACKAGES_DIR", tmp_path / "empty-pkgs")
        with pytest.raises(PackageNotInstalledError):
            load_agent_config("@ghost/creatures/x")

    def test_missing_path_raises_config_not_found(self, tmp_path):
        # New typed error is still a FileNotFoundError for old callers.
        with pytest.raises(ConfigNotFoundError):
            load_agent_config(tmp_path / "ghost")

    def test_tilde_path_expanded(self, tmp_path, monkeypatch):
        agent_dir = tmp_path / "home" / "agents" / "a"
        agent_dir.mkdir(parents=True)
        (agent_dir / "config.yaml").write_text("name: a\n")
        monkeypatch.setenv("HOME", str(tmp_path / "home"))
        monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
        c = load_agent_config("~/agents/a")
        assert c.name == "a"

    # -- scope coherence (E12): every controller key accepts both
    # controller-block and top-level YAML scope -----------------------

    def test_top_level_controller_keys_respected(self, tmp_path):
        # max_messages / ephemeral / tool_format used to be silently
        # ignored at top level.
        (tmp_path / "config.yaml").write_text(
            "name: x\nmax_messages: 7\nephemeral: true\ntool_format: xml\n"
        )
        c = load_agent_config(tmp_path)
        assert c.max_messages == 7
        assert c.ephemeral is True
        assert c.tool_format == "xml"

    def test_controller_scope_wins_over_top_level(self, tmp_path):
        (tmp_path / "config.yaml").write_text(
            "name: x\nmax_messages: 7\ncontroller:\n  max_messages: 3\n"
        )
        c = load_agent_config(tmp_path)
        assert c.max_messages == 3

    def test_llm_profile_yaml_alias_accepted(self, tmp_path):
        # Writing the dataclass field name in YAML used to be silently
        # dropped; it is now an accepted alias for ``llm:``.
        (tmp_path / "config.yaml").write_text("name: x\nllm_profile: openai/gpt-5\n")
        c = load_agent_config(tmp_path)
        assert c.llm_profile == "openai/gpt-5"

    def test_llm_key_wins_over_alias(self, tmp_path):
        (tmp_path / "config.yaml").write_text(
            "name: x\nllm: canonical/sel\nllm_profile: alias/sel\n"
        )
        c = load_agent_config(tmp_path)
        assert c.llm_profile == "canonical/sel"


# ── inheritance ──────────────────────────────────────────────────


class TestResolveInheritance:
    def test_no_base_passthrough(self, tmp_path):
        data = {"name": "x"}
        out = _resolve_inheritance(data, tmp_path)
        assert out == data

    def test_base_unresolvable_raises(self, tmp_path, monkeypatch):
        # E4: a declared-but-unresolvable base used to warn-and-continue,
        # producing an agent missing its base prompt/tools/model.  It is
        # now a hard error.
        with pytest.raises(ConfigNotFoundError, match="base_config"):
            _resolve_inheritance(
                {"name": "x", "base_config": "creatures/missing"}, tmp_path
            )

    def test_base_merge_succeeds(self, tmp_path):
        # /root/creatures/base + child at /root/sub/x
        base_dir = tmp_path / "creatures" / "base"
        base_dir.mkdir(parents=True)
        (base_dir / "config.yaml").write_text("model: base-model\ntemperature: 0.2\n")
        child_dir = tmp_path / "sub"
        child_dir.mkdir()
        out = _resolve_inheritance(
            {"name": "c", "base_config": "creatures/base", "temperature": 0.9},
            child_dir,
        )
        # Child overrides base.
        assert out["temperature"] == 0.9
        # Base value preserved.
        assert out["model"] == "base-model"
        # _base_path tracked.
        assert out["_base_path"] == base_dir

    def test_base_dir_has_no_config(self, tmp_path):
        base_dir = tmp_path / "creatures" / "empty"
        base_dir.mkdir(parents=True)
        child_dir = tmp_path / "sub"
        child_dir.mkdir()
        out = _resolve_inheritance({"base_config": "creatures/empty"}, child_dir)
        # No merge — _base_path not present.
        assert "_base_path" not in out


class TestLoadBaseConfigData:
    def test_recursive_inheritance(self, tmp_path):
        # grandparent → parent → child
        gp = tmp_path / "creatures" / "gp"
        gp.mkdir(parents=True)
        (gp / "config.yaml").write_text("model: gp-model\nname: gp\n")
        parent = tmp_path / "creatures" / "parent"
        parent.mkdir(parents=True)
        (parent / "config.yaml").write_text(
            "name: parent\nbase_config: creatures/gp\ntemperature: 0.4\n"
        )
        out = _load_base_config_data(parent)
        # GP fields propagated through parent.
        assert out["model"] == "gp-model"
        # Parent's own value wins.
        assert out["temperature"] == 0.4

    def test_prompt_chain_tracked(self, tmp_path):
        base_dir = tmp_path / "creatures" / "base"
        base_dir.mkdir(parents=True)
        (base_dir / "config.yaml").write_text(
            "system_prompt_file: prompt.md\nname: base\n"
        )
        (base_dir / "prompt.md").write_text("BASE PROMPT")
        out = _load_base_config_data(base_dir)
        assert out["_prompt_chain"] == [str(base_dir / "prompt.md")]

    def test_no_config_returns_none(self, tmp_path):
        base = tmp_path / "creatures" / "empty"
        base.mkdir(parents=True)
        assert _load_base_config_data(base) is None


class TestPackageConfigRefs:
    def test_package_ref_chain_is_nearest_first(self, tmp_path, monkeypatch):
        pkg = tmp_path / "biome"
        general = pkg / "creatures" / "general"
        swe = pkg / "creatures" / "swe"
        general.mkdir(parents=True)
        swe.mkdir()
        (pkg / "kohaku.yaml").write_text("name: biome\n", encoding="utf-8")
        (general / "config.yaml").write_text("name: general\n", encoding="utf-8")
        (swe / "config.yaml").write_text(
            "name: swe\nbase_config: ../general\n", encoding="utf-8"
        )
        monkeypatch.setattr(loc_mod, "PACKAGES_DIR", tmp_path)
        loaded = load_agent_config("@biome/creatures/swe")
        assert loaded.package_config_refs == [
            "@biome/creatures/swe",
            "@biome/creatures/general",
        ]

    def test_unresolvable_ancestor_is_skipped(self, tmp_path, monkeypatch):
        pkg = tmp_path / "packages" / "biome"
        local_base = tmp_path / "outside" / "base"
        child = pkg / "creatures" / "child"
        local_base.mkdir(parents=True)
        child.mkdir(parents=True)
        (pkg / "kohaku.yaml").write_text("name: biome\n", encoding="utf-8")
        (local_base / "config.yaml").write_text("name: base\n", encoding="utf-8")
        (child / "config.yaml").write_text(
            "name: child\nbase_config: ../../../../outside/base\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(loc_mod, "PACKAGES_DIR", tmp_path / "packages")
        loaded = load_agent_config(child)
        assert loaded.package_config_refs == ["@biome/creatures/child"]

    def test_packaged_creature_without_base_records_itself(self, tmp_path, monkeypatch):
        pkg = tmp_path / "biome"
        general = pkg / "creatures" / "general"
        general.mkdir(parents=True)
        (pkg / "kohaku.yaml").write_text("name: biome\n", encoding="utf-8")
        (general / "config.yaml").write_text("name: general\n", encoding="utf-8")
        monkeypatch.setattr(loc_mod, "PACKAGES_DIR", tmp_path)
        loaded = load_agent_config("@biome/creatures/general")
        assert loaded.package_config_refs == ["@biome/creatures/general"]


# ── _load_prompt_chain / _render_prompt_context ──────────────────


class TestLoadPromptChain:
    def test_chain_concatenated(self, tmp_path):
        p1 = tmp_path / "base.md"
        p1.write_text("BASE")
        p2 = tmp_path / "child.md"
        p2.write_text("CHILD")
        cfg = AgentConfig(name="a", agent_path=tmp_path, system_prompt_file="child.md")
        _load_prompt_chain(cfg, {"_prompt_chain": [str(p1)]})
        assert "BASE" in cfg.system_prompt
        assert "CHILD" in cfg.system_prompt

    def test_no_duplicates_in_chain(self, tmp_path):
        p1 = tmp_path / "shared.md"
        p1.write_text("SHARED")
        cfg = AgentConfig(name="a", agent_path=tmp_path, system_prompt_file="shared.md")
        # Same file in both chain and as child's own.
        _load_prompt_chain(cfg, {"_prompt_chain": [str(p1)]})
        # Should appear only once.
        assert cfg.system_prompt.count("SHARED") == 1

    def test_inline_prompt_appended(self, tmp_path):
        cfg = AgentConfig(name="a", agent_path=tmp_path)
        _load_prompt_chain(cfg, {"_inline_system_prompt": "I am inline"})
        assert "I am inline" in cfg.system_prompt

    def test_no_sources_keeps_default(self, tmp_path):
        cfg = AgentConfig(name="a", agent_path=tmp_path)
        _load_prompt_chain(cfg, {})
        # Default unchanged.
        assert cfg.system_prompt == "You are a helpful assistant."

    def test_falls_back_to_base_path_for_missing(self, tmp_path):
        base = tmp_path / "base"
        base.mkdir()
        (base / "prompt.md").write_text("from-base")
        child = tmp_path / "child"
        child.mkdir()
        cfg = AgentConfig(name="a", agent_path=child, system_prompt_file="prompt.md")
        _load_prompt_chain(cfg, {"_base_path": base})
        assert "from-base" in cfg.system_prompt


class TestRenderPromptContext:
    def test_no_context_files_no_op(self, tmp_path):
        cfg = AgentConfig(name="a", agent_path=tmp_path, system_prompt="static")
        _render_prompt_context(cfg)
        assert cfg.system_prompt == "static"

    def test_renders_with_context(self, tmp_path):
        ctx_file = tmp_path / "char.md"
        ctx_file.write_text("Alice")
        cfg = AgentConfig(
            name="a",
            agent_path=tmp_path,
            system_prompt="hello {{ character }}!",
            prompt_context_files={"character": "char.md"},
        )
        _render_prompt_context(cfg)
        assert cfg.system_prompt == "hello Alice!"

    def test_missing_context_file_leaves_prompt_unrendered(self, tmp_path):
        cfg = AgentConfig(
            name="a",
            agent_path=tmp_path,
            system_prompt="hello {{ character }}!",
            prompt_context_files={"character": "missing.md"},
        )
        _render_prompt_context(cfg)
        # The only context file is missing → no context vars collected →
        # the render step is skipped entirely and the prompt is left
        # verbatim (the ``{{ character }}`` placeholder is untouched).
        assert cfg.system_prompt == "hello {{ character }}!"


class TestBuildAgentConfig:
    def test_full_pipeline(self, tmp_path):
        # Sets up base + child with file-based prompt.
        base = tmp_path / "creatures" / "base"
        base.mkdir(parents=True)
        (base / "config.yaml").write_text("name: base\nsystem_prompt_file: prompt.md\n")
        (base / "prompt.md").write_text("BASE_P")
        child = tmp_path / "creatures" / "child"
        child.mkdir(parents=True)
        cfg = build_agent_config(
            {
                "name": "child",
                "base_config": "creatures/base",
                "system_prompt": "INLINE",
            },
            child,
        )
        # Final prompt is the chain + inline.
        assert "BASE_P" in cfg.system_prompt
        assert "INLINE" in cfg.system_prompt
        assert cfg.name == "child"

    def test_inline_dict_without_path(self):
        # E12: a fully-inline config needs NO path context.
        cfg = build_agent_config(
            {"name": "inline", "system_prompt": "hi", "model": "m"}
        )
        assert cfg.name == "inline"
        assert cfg.system_prompt == "hi"

    def test_inline_dict_without_path_or_name_defaults(self):
        cfg = build_agent_config({"system_prompt": "hi"})
        assert cfg.name == "agent"


# ── global mcp_servers bridge ────────────────────────────────────


class TestMergeGlobalMcpServers:
    """_merge_global_mcp_servers merges the global mcp_servers.yaml as an
    implicit baseline for every creature config."""

    def test_no_global_servers_returns_unchanged(self, monkeypatch):
        monkeypatch.setattr(
            "kohakuterrarium.core.config.load.load_global_mcp_servers",
            lambda: [],
        )
        data = {"name": "x", "mcp_servers": [{"name": "a", "url": "u"}]}
        assert cfg_mod._merge_global_mcp_servers(data) == data

    def test_merges_global_servers(self, monkeypatch):
        monkeypatch.setattr(
            "kohakuterrarium.core.config.load.load_global_mcp_servers",
            lambda: [{"name": "g1", "url": "g"}, {"name": "g2", "url": "g"}],
        )
        data = {"name": "x", "mcp_servers": [{"name": "c1", "url": "c"}]}
        merged = cfg_mod._merge_global_mcp_servers(data)
        names = [s["name"] for s in merged["mcp_servers"]]
        assert names == ["g1", "g2", "c1"]

    def test_creature_wins_on_name_collision(self, monkeypatch):
        monkeypatch.setattr(
            "kohakuterrarium.core.config.load.load_global_mcp_servers",
            lambda: [{"name": "a", "url": "global"}],
        )
        data = {"name": "x", "mcp_servers": [{"name": "a", "url": "creature"}]}
        merged = cfg_mod._merge_global_mcp_servers(data)
        assert [s for s in merged["mcp_servers"] if s["name"] == "a"] == [
            {"name": "a", "url": "creature"}
        ]


class TestSpawnLimits:
    def _load(self, tmp_path, text):
        path = tmp_path / "agent.yaml"
        path.write_text(f"name: x\n{text}", encoding="utf-8")
        return load_agent_config(path).spawn

    def test_limits_are_read_and_default_to_unset(self, tmp_path):
        assert self._load(tmp_path, "") == SpawnConfig()
        spawn = self._load(tmp_path, "spawn: {first: unlimited, ratio: 1, limit: 0}\n")
        assert spawn == SpawnConfig(first="unlimited", ratio=1, limit=0)

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            ("spawn: 3\n", "must be a mapping"),
            ("spawn: {depth: 2}\n", "Unknown key in spawn: depth"),
            ("spawn: {limit: -1}\n", "spawn.limit"),
            ("spawn: {first: true}\n", "spawn.first"),
            ("spawn: {first: 1.5}\n", "spawn.first"),
            ("spawn: {ratio: 1.5}\n", "spawn.ratio"),
            ("spawn: {ratio: true}\n", "spawn.ratio"),
        ],
    )
    def test_a_bad_limit_is_a_config_error(self, tmp_path, text, message):
        with pytest.raises(ConfigError, match=message):
            self._load(tmp_path, text)

    def test_limits_survive_the_saved_config(self):
        config = AgentConfig(name="x", spawn=SpawnConfig(first=1, limit=4))
        saved = pack_agent_config(config)
        assert unpack_agent_config(saved).spawn == config.spawn
        # Limits of a kind that is gone are not read.
        saved["spawn"] = {"generations": 1, "total": "unlimited"}
        assert unpack_agent_config(saved).spawn == SpawnConfig()


def test_a_saved_sub_agent_entry_keeps_what_was_said_and_what_was_not():
    entries = [
        SubAgentConfigItem("explore"),
        SubAgentConfigItem("critic", tools=[], can_modify=False),
        SubAgentConfigItem("fork", tools=["read"], options={"model": None}),
    ]
    saved = pack_agent_config(AgentConfig(name="x", subagents=entries))
    assert saved["subagents"][0].keys().isdisjoint({"tools", "can_modify"})
    assert unpack_agent_config(saved).subagents == entries


def test_an_older_saved_entry_with_empty_tools_says_nothing_about_them():
    older = {"type": "builtin", "module": None, "config_name": None}
    older |= {"description": None, "interactive": False, "options": {}}
    saved = {
        "name": "x",
        "subagents": [
            {"name": "explore", "tools": [], "can_modify": False, **older},
            {"name": "critic", "tools": ["read"], "can_modify": True, **older},
        ],
    }
    assert unpack_agent_config(saved).subagents == [
        SubAgentConfigItem("explore"),
        SubAgentConfigItem("critic", tools=["read"], can_modify=True),
    ]


@pytest.mark.parametrize(
    ("written", "memory"),
    [
        ("false", {"enabled": False}),
        ("true", {"enabled": True}),
        ("{folder: x}", {"folder": "x"}),
    ],
)
def test_memory_is_a_block_or_switched_off(tmp_path, written, memory):
    path = tmp_path / "config.yaml"
    path.write_text(f"name: a\nmemory: {written}\n", encoding="utf-8")
    assert load_agent_config(tmp_path).memory == memory
