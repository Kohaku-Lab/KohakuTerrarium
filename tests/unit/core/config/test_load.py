"""Unit tests for :mod:`kohakuterrarium.core.config.load`."""

import pytest

from kohakuterrarium.core.config.load import (
    build_agent_config,
    find_config_file,
    load_agent_config,
    load_config_file,
)
from kohakuterrarium.core.config.serde import pack_agent_config, unpack_agent_config
from kohakuterrarium.core.config.types import (
    AgentConfig,
    SpawnConfig,
    SubAgentConfigItem,
)
from kohakuterrarium.errors import ConfigNotFoundError
from kohakuterrarium.packages import locations as loc_mod


def _write(folder, files):
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8")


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
    "file, text",
    [
        ("config.yaml", "name: x\nsystem_prompt_file: p.md\n"),
        ("config.yml", "name: x\nsystem_prompt_file: p.md\n"),
        ("config.json", '{"name": "x", "system_prompt_file": "p.md"}'),
        ("config.toml", 'name = "x"\nsystem_prompt_file = "p.md"\n'),
    ],
)
def test_a_creature_is_read_from_its_folder_or_its_file(
    tmp_path, monkeypatch, file, text
):
    folder = tmp_path / "home" / "x"
    folder.mkdir(parents=True)
    (folder / file).write_text(text)
    (folder / "p.md").write_text("Beside the config.")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    for given in (folder, folder / file, "~/x"):
        config = load_agent_config(given)
        assert (config.name, config.agent_path) == ("x", folder)
        assert config.system_prompt == "Beside the config."


class TestFindConfigFile:

    def test_yaml_wins_priority(self, tmp_path):
        (tmp_path / "config.yaml").write_text("a: 1")
        (tmp_path / "config.json").write_text("{}")
        assert find_config_file(tmp_path).name == "config.yaml"


class TestLoadConfigFile:

    def test_unsupported_format(self, tmp_path):
        p = tmp_path / "config.xml"
        p.write_text("<root/>")
        with pytest.raises(ValueError, match="Unsupported"):
            load_config_file(p)


@pytest.mark.parametrize(
    "named",
    [
        "'@pkg/creatures/base'",
        "\"'@pkg/creatures/base'\"",
        "creatures/base",
        "../../creatures/base",
    ],
)
def test_a_base_is_found_in_a_package_a_project_or_beside(tmp_path, monkeypatch, named):
    monkeypatch.setattr(loc_mod, "PACKAGES_DIR", tmp_path / "packages")
    files = {
        "packages/pkg/kohaku.yaml": "name: pkg\n",
        "packages/pkg/creatures/base/config.yaml": "model: of-the-base\n",
        "creatures/base/config.yaml": "model: of-the-base\n",
        "sub/child/config.yaml": f"base_config: {named}\n",
    }
    _write(tmp_path, files)
    assert load_agent_config(tmp_path / "sub" / "child").model == "of-the-base"


@pytest.mark.parametrize(
    "named", ["'@pkg/creatures/gone'", "'@gone/base'", "creatures/gone", "../gone"]
)
def test_a_creature_without_its_base_does_not_start(tmp_path, monkeypatch, named):
    """It would run without its prompt, tools and model, and nobody would know why."""
    monkeypatch.setattr(loc_mod, "PACKAGES_DIR", tmp_path / "packages")
    files = {"packages/pkg/kohaku.yaml": "name: pkg\n"}
    _write(tmp_path, {**files, "child/config.yaml": f"base_config: {named}\n"})
    with pytest.raises(ConfigNotFoundError, match="gone"):
        load_agent_config(tmp_path / "child")


@pytest.mark.parametrize(
    ("own", "prompt"),
    [
        ("", "ROOT\n\nBASE"),
        ("system_prompt_file: own.md", "ROOT\n\nOWN\n\nBASE"),
        ("system_prompt: INLINE", "ROOT\n\nINLINE"),
        # A file that only the base has.
        ("system_prompt_file: other.md", "ROOT\n\nOTHER\n\nBASE"),
        ("prompt_mode: replace", "You are a helpful assistant."),
        ("prompt_mode: replace\nsystem_prompt: INLINE", "INLINE"),
        ("prompt_mode: replace\nsystem_prompt_file: own.md", "OWN"),
        ("no_inherit: [system_prompt]", "ROOT"),
        ("no_inherit: [system_prompt_file]", "BASE"),
        ("no_inherit: [system_prompt_file]\nsystem_prompt_file: own.md", "OWN\n\nBASE"),
    ],
)
def test_the_prompt_is_put_together_from_all_a_creature_builds_on(
    tmp_path, own, prompt
):
    files = {
        "root/config.yaml": "system_prompt_file: root.md\n",
        "root/root.md": "ROOT",
        "base/config.yaml": "base_config: ../root\nsystem_prompt: BASE\n",
        "base/other.md": "OTHER",
        "own/config.yaml": f"base_config: ../base\n{own}\n",
        "own/own.md": "OWN",
    }
    _write(tmp_path, files)
    assert load_agent_config(tmp_path / "own").system_prompt == prompt


def test_the_prompt_file_a_creature_has_from_its_base_is_said_once(tmp_path):
    files = {
        "base/config.yaml": "system_prompt_file: base.md\n",
        "base/base.md": "BASE",
        "own/config.yaml": "base_config: ../base\n",
    }
    _write(tmp_path, files)
    assert load_agent_config(tmp_path / "own").system_prompt == "BASE"


def test_a_prompt_whose_context_file_is_gone_stays_as_it_is_written(tmp_path):
    config = {
        "system_prompt": "hello {{ character }}!",
        "prompt_context_files": {"character": "missing.md"},
    }
    assert build_agent_config(config, tmp_path).system_prompt == (
        "hello {{ character }}!"
    )


@pytest.mark.parametrize(
    ("key", "value", "other"),
    [
        ("model", "gpt-4", "gpt-3"),
        ("temperature", 0.5, 0.9),
        ("max_messages", 3, 7),
        ("ephemeral", True, False),
        ("tool_format", "xml", "native"),
        ("mcp_tool_listing", "full", "compact"),
        ("background_jobs", False, True),
        ("llm", "openai/gpt-5", "openai/other"),
        ("llm_profile", "openai/gpt-5", "openai/other"),
    ],
)
def test_a_controller_key_counts_in_both_places_and_the_block_wins(
    tmp_path, key, value, other
):
    """Read in one place only, what stands in the other is lost without a word."""
    field = "llm_profile" if key == "llm" else key
    block = {"controller": {key: value}}
    for written in ({key: value}, block, {**block, key: other}):
        config = build_agent_config(written, tmp_path)
        assert getattr(config, field) == value
        assert getattr(unpack_agent_config(pack_agent_config(config)), field) == value


def test_keys_that_are_called_otherwise_too(tmp_path):
    both = {"llm": "canonical/sel", "llm_profile": "alias/sel"}
    former = {"framework_hints": {"a": "b"}}
    config = build_agent_config({**both, **former}, tmp_path)
    assert config.llm_profile == "canonical/sel"
    assert config.framework_hint_overrides == {"a": "b"}


def test_the_provider_tools_a_creature_does_not_want_are_read(tmp_path):
    names = ["web_search", "image_gen"]
    config = build_agent_config({"disable_provider_tools": names}, tmp_path)
    assert config.disable_provider_tools == names


def test_numeric_variation_selections_load_as_text(tmp_path):
    chosen = {"context": 500000, "reasoning": "high"}
    config = {"controller": {"variation_selections": chosen}}
    assert build_agent_config(config, tmp_path).variation_selections == {
        "context": "500000",
        "reasoning": "high",
    }


def test_a_variable_is_filled_in_from_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("MY_MODEL", "gpt-7")
    _write(tmp_path, {"config.yaml": "model: ${MY_MODEL}\n"})
    assert load_agent_config(tmp_path).model == "gpt-7"


def test_a_config_without_a_folder_needs_no_name():
    config = build_agent_config({"system_prompt": "hi", "model": "m"})
    assert (config.name, config.system_prompt, config.model) == ("agent", "hi", "m")


@pytest.mark.parametrize("folder", [".", "gone"])
def test_a_folder_without_a_config_is_told_as_missing(tmp_path, folder):
    with pytest.raises(ConfigNotFoundError):
        load_agent_config(tmp_path / folder)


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


class TestPackageConfigRefs:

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


class TestSpawnLimits:
    def _load(self, tmp_path, text):
        path = tmp_path / "agent.yaml"
        path.write_text(f"name: x\n{text}", encoding="utf-8")
        return load_agent_config(path).spawn

    def test_limits_are_read_and_default_to_unset(self, tmp_path):
        assert self._load(tmp_path, "") == SpawnConfig()
        spawn = self._load(tmp_path, "spawn: {first: unlimited, ratio: 1, limit: 0}\n")
        assert spawn == SpawnConfig(first="unlimited", ratio=1, limit=0)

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


def test_files_of_an_inherited_config_are_found_where_they_are(tmp_path):
    """The folder of the creature wins, then each folder it builds on."""
    texts = {
        "old/config.yaml": (
            "tools: [{name: t, type: custom, module: ./custom/t.py, class: T}]\n"
            "subagents: [{name: s, type: custom, prompt_file: prompts/s.md}]\n"
            "prompt_context_files: {rules: rules.md, style: style.md}\n"
            "system_prompt: '{{ rules }} {{ style }}'\n"
        ),
        "old/custom/t.py": "",
        "old/prompts/s.md": "old",
        "old/rules.md": "old rules",
        "old/style.md": "old style",
        "mid/config.yaml": "base_config: ../old\n",
        "mid/prompts/s.md": "mid",
        "own/config.yaml": "base_config: ../mid\n",
        "own/style.md": "own style",
    }
    _write(tmp_path, texts)
    own = tmp_path / "own"
    config = load_agent_config(own)
    assert "old rules own style" in config.system_prompt
    assert (own / config.tools[0].module).samefile(tmp_path / "old/custom/t.py")
    prompt = config.subagents[0].options["prompt_file"]
    assert (own / prompt).samefile(tmp_path / "mid/prompts/s.md")


@pytest.mark.parametrize(
    ("older", "kept"),
    [(False, (0.7, "medium")), (True, (None, None))],
    ids=["written by the creature", "a default of an earlier KT"],
)
def test_a_saved_config_tells_a_written_value_from_an_earlier_default(older, kept):
    config = AgentConfig(name="x", temperature=0.7, reasoning_effort="medium")
    saved = pack_agent_config(config)
    if older:
        del saved["knobs_stated_only"]
    opened = unpack_agent_config(saved)
    assert (opened.temperature, opened.reasoning_effort) == kept
