"""Unit tests for :mod:`kohakuterrarium.bootstrap.plugins`."""

import sys
import textwrap

import pytest

from kohakuterrarium.bootstrap import plugins as plug_mod
from kohakuterrarium.bootstrap.plugins import _load_one, init_plugins
from kohakuterrarium.bootstrap.problems import noting
from kohakuterrarium.builtins.plugin_catalog import list_catalog_plugins
from kohakuterrarium.core.config.words import LANGUAGES, in_all_languages, translated
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.packages.gone import lost_limits
from kohakuterrarium.packages.locations import packages_dir
from kohakuterrarium.studio.catalog.builtins import (
    get_extension_modules,
    list_extension_packages,
)
from kohakuterrarium.studio.catalog.catalog_sources import package_entries


@pytest.fixture(autouse=True)
def _no_packages(monkeypatch):
    """Prevent the test from picking up real installed packages."""
    monkeypatch.setattr(plug_mod, "list_packages", lambda: [])
    monkeypatch.setattr(plug_mod, "ensure_package_importable", lambda n: None)
    # Without those of KT, a list holds only what a test puts there.
    monkeypatch.setattr(plug_mod, "list_catalog_plugins", lambda: [])
    monkeypatch.setattr(plug_mod, "lookup_plugin", lambda name: None)


def _package(monkeypatch, name, *plugins):
    found = [{"name": name, "plugins": list(plugins)}]
    monkeypatch.setattr(plug_mod, "list_packages", lambda: found)


def test_a_broken_plugin_of_a_package_is_named_and_stops_nobody(monkeypatch):
    ghost = {"name": "ghost", "module": "no.such.mod", "class": "X"}
    _package(monkeypatch, "bad-pkg", "junk", 42, ghost)
    notes = []
    with noting(notes):
        mgr = init_plugins([], strict=True)
    # The creature runs without it, and the user hears of it.
    assert "ghost" not in [p["name"] for p in mgr.list_plugins()]
    [note] = notes
    assert "@bad-pkg" in note and "'ghost'" in note
    assert translated(note, "zh-TW") != note


@pytest.mark.parametrize(
    "configured, on",
    [
        ([], False),
        ([{"name": "biome_disc", "type": "builtin"}], True),
        (
            [{"name": "biome_disc", "module": "biome_plug", "class": "BiomePlugin"}],
            True,
        ),
    ],
)
def test_a_plugin_of_a_package_is_there_once_and_on_only_when_configured(
    monkeypatch, tmp_path, configured, on
):
    (tmp_path / "biome_plug.py").write_text(textwrap.dedent("""
            from kohakuterrarium.modules.plugin.base import BasePlugin

            class BiomePlugin(BasePlugin):
                name = "biome_disc"
            """))
    monkeypatch.syspath_prepend(str(tmp_path))
    entry = {"name": "biome_disc", "module": "biome_plug", "class": "BiomePlugin"}
    _package(monkeypatch, "biome", {**entry, "description": "Keeps the moss wet."})
    mgr = init_plugins(configured)
    sys.modules.pop("biome_plug", None)
    [listed] = mgr.list_plugins()
    assert (listed["name"], listed["enabled"]) == ("biome_disc", on)
    # The list says what the package says of it.
    assert configured or listed["description"] == "Keeps the moss wet."


@pytest.mark.parametrize("entry", [{}, {"module": "pots.old", "class": "Old"}])
@pytest.mark.parametrize(
    "said, instead, abroad",
    [
        ("replaced_by: new_jar", "new_jar", "new_jar"),
        (
            "gone: true, description: The jar closes by itself., "
            "description_i18n: {ja: 瓶は自分で閉まる。}",
            "The jar closes by itself.",
            "瓶は自分で閉まる。",
        ),
        ("gone: true", "", ""),
    ],
)
def test_a_config_with_a_plugin_that_is_gone_starts_and_says_what_to_use(
    entry, said, instead, abroad
):
    folder = packages_dir() / "pots"
    folder.mkdir(parents=True)
    (folder / "kohaku.yaml").write_text(
        "name: pots\nplugins:\n  - {name: old_jar, module: pots.old, class: Old, "
        f"{said}}}\n",
        encoding="utf-8",
    )
    notes = []
    with noting(notes):
        manager = init_plugins([{"name": "old_jar", **entry}], strict=True)
    [note] = notes
    assert "old_jar" in note and instead in note and not manager.list_plugins()
    # The user reads all of it in their language.
    japanese = translated(note, "ja")
    assert abroad in japanese and "entry does" not in japanese
    assert not instead or instead == abroad or instead not in japanese
    # No list of what there is offers it.
    assert "old_jar" not in {one["name"] for one in package_entries("plugins")}
    [package] = list_extension_packages()
    assert package["plugins"] == get_extension_modules("pots", "plugins") == []


@pytest.mark.parametrize(
    "written, is_told",
    [
        ({"options": {"budget": 5.0}}, True),
        ({"options": {"options": {"budget": 5.0}}}, True),
        ({"options": {"budget": 0}}, False),
        ({"options": {"budget": 5.0}, "enabled": False}, False),
    ],
)
def test_a_limit_that_no_longer_holds_is_told_first_and_with_its_value(
    written, is_told
):
    folder = packages_dir() / "pots"
    folder.mkdir(parents=True)
    (folder / "kohaku.yaml").write_text(
        "name: pots\nplugins:\n  - {name: old_jar, gone: true}\n"
        "  - {name: old_purse, gone: true, limits: {budget: budget.turn_budget.hard}}\n",
        encoding="utf-8",
    )
    notes = []
    with noting(notes):
        init_plugins([{"name": "old_jar"}, {"name": "old_purse", **written}])
    assert len(notes) == 2
    assert ("`budget: 5.0`" in notes[0]) is is_told
    where = "`turn_budget: {soft: 4.0, hard: 5.0}`"
    assert (where in translated(notes[0], "de")) is is_told
    assert "old_purse" in notes[0 if is_told else 1]
    assert translated(notes[0], "de") != notes[0]


@pytest.mark.parametrize(
    "options, value",
    [
        ({"purse": 5}, {"soft": 4.0, "hard": 5}),
        ({"purse": 5, "warn": 0.5, "stop": True}, {"soft": 2.5, "hard": 5}),
        ({"purse": 5, "warn": 1}, {"hard": 5}),
        ({"options": {"purse": 5, "stop": False}}, {"soft": 4.0}),
        ({"purse": 5, "warn": 0, "stop": False}, {"soft": 5}),
        ({"purse": -1}, None),
    ],
)
def test_a_lost_limit_is_what_it_was_at_its_new_place(options, value):
    folder = packages_dir() / "pots"
    folder.mkdir(parents=True)
    (folder / "kohaku.yaml").write_text(
        "name: pots\nplugins:\n  - name: old_purse\n    module: pots.old_purse\n"
        "    gone: true\n    limits: {purse: budget.cost_budget.hard}\n"
        "    limit_options: {soft: warn, stops: stop}\n",
        encoding="utf-8",
    )
    assert [one.value for one in lost_limits("old_purse", options)] == (
        [value] if value else []
    )
    # A config may call it something else.
    for limit in lost_limits("mine", options, "pots.old_purse"):
        assert limit.value == value and "'mine'" in limit.held
        said = in_all_languages(limit.held)
        assert len(said) == len(LANGUAGES)
        assert all("Write that" not in text for text in said.values())


@pytest.mark.parametrize(
    "entry, says",
    [
        ("ghost_name", "ghost_name"),
        ({"name": ""}, "missing module/class"),
        ({"name": "x", "module": "no_such_mod_xyz", "class": "C"}, "Failed to load"),
        ({"name": "x", "module": "notplug", "class": "NotAPlugin"}, "BasePlugin"),
    ],
)
def test_a_configured_plugin_never_vanishes_in_silence(
    monkeypatch, tmp_path, entry, says
):
    """It may be the sandbox, or what asks before a call."""
    (tmp_path / "notplug.py").write_text("class NotAPlugin:\n    pass\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    with pytest.raises(ConfigError, match=says):
        init_plugins([entry], strict=True)
    notes = []
    with noting(notes):
        assert init_plugins([entry]).list_plugins() == []
    assert len(notes) == 1 and says in notes[0]


def test_what_a_config_says_goes_before_a_default_plugin():
    spec = next(s for s in list_catalog_plugins() if s["name"] == "budget")
    own = {**spec, "options": {"turn_budget": [20, 40]}}
    mgr = init_plugins([own], default_plugin_specs=[spec])
    [budget] = mgr.list_plugins_with_options()
    assert budget["options"]["turn_budget"] == [20, 40]


BUILTIN_OPTIONS = [
    pytest.param(spec, option, schema, id=f"{spec['name']}-{option}")
    for spec in list_catalog_plugins()
    for option, schema in _load_one(spec, None).option_schema().items()
]


@pytest.mark.parametrize("spec, option, schema", BUILTIN_OPTIONS)
def test_every_option_of_a_builtin_plugin_can_be_set_in_a_config(spec, option, schema):
    value = schema.get("default")
    if type(value) in (int, float):
        value += 1
    plugin = _load_one({**spec, "options": {option: value}}, None, strict=True)
    assert plugin.get_options().get(option) == value
