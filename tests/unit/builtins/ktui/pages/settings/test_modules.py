"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.pages.settings.modules`: a real
creature's plugins and tools, switched and set through the page's rows."""

from kohakuterrarium.builtins.ktui.pages.settings.modules import (
    PLUGIN,
    TOOLS,
    _about,
)
from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin
from tests.helpers.ktui_settings import hosted


async def _loaded(tmp_path, **shell):
    engine, made = await hosted(tmp_path, **shell)
    modules = made.page.modules
    await modules.load("alice")
    return engine, made, modules, made.entries["alice"]


def _row(modules, entry, name, kinds=TOOLS):
    return next(r for r in modules.rows(entry, kinds) if r.label == name)


async def test_rows_show_origin_and_state(tmp_path):
    engine, _, modules, entry = await _loaded(tmp_path)
    try:
        entry.agent.set_tool_enabled("info", False)
        await modules.load("alice")
        lab = _row(modules, entry, "lab_query")
        assert lab.detail == "mcp:sandbox-lab · lab_query tool"
        assert lab.on is True and _row(modules, entry, "info").on is False
        assert not lab.enter, "nothing to set"
        limiter = _row(modules, entry, "limiter", (PLUGIN,))
        assert limiter.enter == "options" and "``" not in limiter.detail
    finally:
        await engine.shutdown()


async def test_unread_modules_are_read_once(tmp_path):
    engine, shell = await hosted(tmp_path)
    try:
        modules, entry = shell.page.modules, shell.entries["alice"]
        first = modules.rows(entry, TOOLS)
        assert [r.label for r in first] == ["loading…"]
        assert modules.rows(entry, TOOLS) == first
        assert len(shell.tasks) == 1
        await shell.settle()
        assert _row(modules, entry, "info").on is True
    finally:
        await engine.shutdown()


async def test_switching_changes_the_running_creature(tmp_path):
    engine, shell, modules, entry = await _loaded(tmp_path)
    try:
        plugins = entry.agent.plugins
        assert plugins.is_enabled("limiter")
        await modules.toggle(entry, "plugin:limiter")
        assert not plugins.is_enabled("limiter")
        assert shell.notices[-1] == ("limiter: off for alice", "success")
        assert _row(modules, entry, "limiter", (PLUGIN,)).on is False
        await modules.toggle(entry, "plugin:limiter")
        assert plugins.is_enabled("limiter")

        await modules.toggle(entry, "tool:info")
        assert entry.agent.is_tool_enabled("info") is False
        text, tone = shell.notices[-1]
        assert tone == "warning" and text.startswith("Warning: 'info'")
    finally:
        await engine.shutdown()


async def test_a_switch_that_fails_says_so_and_keeps_the_state(tmp_path):
    engine, shell, modules, entry = await _loaded(tmp_path)
    try:
        await modules.toggle(entry, "plugin:nobody")
        text, tone = shell.notices[-1]
        assert tone == "error" and "nobody" in text
        assert entry.agent.plugins.is_enabled("limiter")
    finally:
        await engine.shutdown()


async def test_the_menu_offers_what_a_module_has(tmp_path):
    engine, shell, modules, entry = await _loaded(tmp_path, choices=["toggle", None])
    try:
        await modules.menu(entry, "tool:lab_query")
        assert shell.menus == [["toggle"]]
        assert entry.agent.is_tool_enabled("lab_query") is False
        await modules.menu(entry, "plugin:limiter")
        assert shell.menus[-1] == ["toggle", "options"]
    finally:
        await engine.shutdown()


async def test_a_wrong_number_keeps_the_old_value_and_says_why(tmp_path):
    engine, shell, modules, entry = await _loaded(
        tmp_path, answers=[{"limit": "many"}, {"limit": "12"}, {"limit": "5"}]
    )
    try:
        limiter = entry.agent.plugins.get_plugin("limiter")
        seen = []
        ask = shell.forms.ask

        async def watched(title, fields, save):
            async def checked(values):
                wrong = await save(values)
                seen.append(limiter.get_options()["limit"])
                return wrong

            return await ask(title, fields, checked)

        shell.forms.ask = watched
        await modules.options(entry, "plugin:limiter")
        why = {"limit": "takes a whole number from 0 to 9"}
        assert shell.wrong == [why, why]
        assert seen == [3, 3, 5]
        assert limiter.get_options() == {"limit": 5, "names": ["a", "b"]}
    finally:
        await engine.shutdown()


async def test_only_what_was_changed_is_sent_and_a_refusal_names_its_field(
    tmp_path, monkeypatch
):
    engine, shell, modules, entry = await _loaded(
        tmp_path, answers=[{"names": "a, c"}, {"names": ""}]
    )
    try:
        limiter = entry.agent.plugins.get_plugin("limiter")
        sent = []
        set_options = limiter.set_options

        def picky(values):
            sent.append(values)
            if "c" in values["names"]:
                raise ValueError("'names' takes no c")
            return set_options(values)

        monkeypatch.setattr(limiter, "set_options", picky)
        await modules.options(entry, "plugin:limiter")
        assert sent == [{"names": ["a", "c"]}, {"names": []}]
        assert shell.wrong == [{"names": "'names' takes no c"}]
        assert limiter.get_options()["names"] == []
    finally:
        await engine.shutdown()


async def test_options_without_a_schema_are_one_json_field(tmp_path, monkeypatch):
    engine, shell, modules, entry = await _loaded(
        tmp_path, answers=[{"options": "{"}, {"options": '{"a": 2}'}]
    )
    try:
        sent = []

        class _Service:
            async def get_module_options(self, cid, kind, name):
                return {"schema": {}, "options": {"a": 1}}

            async def set_module_options(self, cid, kind, name, values):
                sent.append(values)

            async def list_modules(self, cid):
                return []

        monkeypatch.setattr(engine, "remote_service", _Service(), raising=False)
        await modules.options(entry, "plugin:limiter")
        [field] = shell.form[1]
        assert field["label"] == "options (json)" and field["value"] == '{"a": 1}'
        assert shell.wrong[0]["options"].startswith("not JSON")
        assert sent == [{"a": 2}]
    finally:
        await engine.shutdown()


def test_about_joins_origin_and_description():
    assert _about({"description": "plain"}) == "plain"
    assert _about({"origin": {"label": "builtin"}, "description": ""}) == "builtin"
    assert _about({}) == ""


async def test_a_guard_that_is_on_tells_what_it_does_not_hold(tmp_path):
    engine, _, modules, entry = await _loaded(tmp_path)
    try:
        plugins = entry.agent.plugins
        plugins.register(SandboxPlugin())
        await modules.load("alice")
        rows = modules.rows(entry, (PLUGIN,))
        told = [row for row in rows if row.faint]
        assert "MCP servers" in {row.label for row in told}
        assert not any(row.action for row in told)
        plugins.disable("sandbox")
        await modules.load("alice")
        assert not [row for row in modules.rows(entry, (PLUGIN,)) if row.faint]
    finally:
        await engine.shutdown()
