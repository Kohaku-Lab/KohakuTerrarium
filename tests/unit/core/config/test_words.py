"""The table of what can be wrong with a config, in the languages of the web page."""

import ast
import re
from pathlib import Path

import pytest

import kohakuterrarium
from kohakuterrarium.bootstrap.tools import removed_tools
from kohakuterrarium.bootstrap.unknown import unknown_options
from kohakuterrarium.builtins.plugins.budget.plugin import BudgetPlugin
from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.builtins.tools.web.missing import DEEPSEEK_KEY
from kohakuterrarium.core.config.types import AgentConfig, ToolConfigItem
from kohakuterrarium.core.config.words import (
    LANGUAGES,
    PIECES,
    SENTENCES,
    in_all_languages,
    translated,
)
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.utils.config_dir import speaks_from
from kohakuterrarium.utils.tool_names import REMOVED_TOOLS

SOURCE = Path(kohakuterrarium.__file__).parent
# Where a config file is read and what it names is built.
READERS = """bootstrap/agent_init.py bootstrap/io.py bootstrap/plugins.py
bootstrap/subagents.py bootstrap/tools.py bootstrap/triggers.py core/config/load.py
core/config/resolve.py core/config/check/creature.py core/output_wiring.py
core/termination.py llm/recovery/outage.py modules/plugin/option_validation.py
modules/sandbox/presets.py modules/sandbox/profile.py modules/tool/doc_mode.py
skills/settings.py terrarium/config.py""".split()
RAISE = {
    "ConfigError",
    "ConfigNotFoundError",
    "PluginOptionError",
    "ValueError",
    "at_place",
}


def _fields(text):
    return set(re.findall(r"\{(\w+)\}", text))


def test_every_sentence_has_its_values_in_every_language():
    for text, others in (SENTENCES | PIECES).items():
        assert len(others) == len(LANGUAGES), text
        for other in others:
            assert _fields(other) <= _fields(text), (text, other)


def test_a_sentence_is_not_taken_for_another_with_the_same_beginning():
    """What the shorter sentence lets stand for a name would be left in English."""
    told = "quarry: github.com has no such repository, or it is private.\nGit clone failed: no"
    assert "such repository" not in translated(told, "zh-TW")
    assert "github.com" in translated(told, "zh-TW")
    assert "kohaku.yaml" in translated("/my work/x has no kohaku.yaml", "zh-TW")


def _written(node):
    """The sentence of a literal, with stand-ins for its values; None for another node."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if not isinstance(node, ast.JoinedStr):
        return None
    return "".join(
        (
            part.value
            if isinstance(part, ast.Constant)
            else "'x'" if part.conversion == ord("r") else "number"
        )
        for part in node.values
    )


@pytest.mark.parametrize("file", READERS)
def test_no_sentence_about_a_config_is_only_in_english(file):
    tree = ast.parse((SOURCE / file).read_text(encoding="utf-8"))
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    said = [
        _written(argument)
        for call in calls
        if getattr(call.func, "id", "")
        in RAISE | {"config_note", "config_problem", "unusable"}
        for argument in call.args
    ]
    assert [
        one for one in said if one and " " in one and not in_all_languages(one)
    ] == []


@pytest.mark.parametrize("others", [[], ["ask"]])
def test_a_tool_that_is_gone_is_told_in_every_language(others):
    named = [ToolConfigItem(name=name) for name in REMOVED_TOOLS]
    registry = Registry()
    for name in others:
        registry.register_tool(get_builtin_tool(name))
    said = removed_tools(AgentConfig(name="old", tools=named), registry)
    assert len(said) == len(REMOVED_TOOLS)
    assert all(len(in_all_languages(one)) == len(LANGUAGES) for one in said), said


def test_what_nobody_translated_stays_as_it_is():
    for text in ("", "connection refused: 10.0.0.1: x", "a: b: c", "`tools` is odd"):
        assert translated(text, "ja") == text and in_all_languages(text) == {}


def test_where_a_lost_limit_is_set_now_is_said_in_the_language_of_the_rest():
    said = translated(
        "The limit `budget_usd: 5.0` does not hold any more: the package 'kt-biome' has "
        "no plugin 'budget_guard' now. Set it in the plugin 'budget': "
        "`cost_budget: {hard: 5.0}`",
        "zh-TW",
    )
    assert "`cost_budget: {hard: 5.0}`" in said and "Set it" not in said


def test_the_unknown_reason_inside_a_known_sentence_stays():
    said = translated("a.yaml: Failed to load plugin 'p' (m.C): boom: 5", "zh-TW")
    assert said.startswith("a.yaml: 無法載入外掛") and said.endswith("boom: 5")


def test_an_option_nobody_has_is_told_whole():
    [said] = unknown_options(BudgetPlugin(), {"turn_bugdet": 3})
    for text in in_all_languages(said).values():
        assert "`turn_bugdet`" in text and "turn_budget" in text
        assert "option `" not in text and "nothing" not in text


def test_the_reason_of_a_plugin_that_did_nothing_is_translated_with_it():
    said = translated(
        "The plugin sandbox failed in on_load, so it did nothing there: "
        "Unknown sandbox profile 'x'; expected one of: PURE",
        "zh-TW",
    )
    assert "沙盒沒有設定檔 'x'" in said and "Unknown" not in said


def test_the_command_of_a_server_with_its_own_folder_is_translated_whole(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "own"))
    undo = speaks_from("server")
    try:
        said = f"The options of the tool 'web_search' do not work: {DEEPSEEK_KEY}"
    finally:
        undo()
    assert "For FOLDER" in said
    for text in in_all_languages(said).values():
        assert "kt config key set deepseek --home-dir FOLDER" in text
        assert "For FOLDER" not in text and "server was started" not in text
