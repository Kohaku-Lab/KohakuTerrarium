"""Which of the plugins of KT run in a creature that names none."""

from kohakuterrarium.builtins import plugin_catalog


def test_only_what_changes_no_decision_of_the_user_is_on_by_itself():
    names = {entry["name"] for entry in plugin_catalog.list_catalog_plugins()}
    policies = {"budget", "permgate", "sandbox", "goal", "compact.auto", "gems"}
    assert policies <= names
    on = {name for name in names if plugin_catalog.is_default_on(name)}
    assert "repeat_guard" in on and not on & policies


def test_a_pack_brings_its_plugins_and_a_name_itself():
    def resolved(*names):
        return [spec["name"] for spec in plugin_catalog.resolve_plugin_specs(names)]

    assert "compact.auto" in resolved("auto-compact")
    assert "goal" not in resolved("auto-compact")
    assert resolved("goal") == ["goal"]
