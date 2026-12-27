"""Unit tests for :mod:`kohakuterrarium.terminal.ktui.pages.settings.modules`: a real
creature's plugins and tools, switched and set through the page's rows."""

from contextlib import asynccontextmanager
from types import SimpleNamespace

from kohakuterrarium.builtins.plugins.browser.plugin import BrowserPlugin
from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin
from kohakuterrarium.terminal.ktui.pages.settings.modules import (
    PLUGIN,
    SERVER,
    TOOLS,
)
from tests.helpers.terminal.ktui_settings import hosted
from tests.helpers.waiting import wait_until


@asynccontextmanager
async def _shown(tmp_path, load=True, **shell):
    engine, made = await hosted(tmp_path, **shell)
    try:
        if load:
            await made.page.modules.load("alice")
        yield made, made.page.modules, made.entries["alice"]
    finally:
        await engine.shutdown()


def _row(modules, entry, name, kinds=TOOLS):
    return next(r for r in modules.rows(entry, kinds) if r.label == name)


async def test_unread_modules_are_read_once(tmp_path):
    async with _shown(tmp_path, load=False) as (shell, modules, entry):
        first = modules.rows(entry, TOOLS)
        assert [r.label for r in first] == ["loading…"]
        assert modules.rows(entry, TOOLS) == first
        assert len(shell.tasks) == 1
        await shell.settle()
        assert _row(modules, entry, "info").on is True


async def test_switching_changes_the_running_creature(tmp_path):
    async with _shown(tmp_path) as (shell, modules, entry):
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


async def test_a_switch_that_fails_says_so_and_keeps_the_state(tmp_path):
    async with _shown(tmp_path) as (shell, modules, entry):
        await modules.toggle(entry, "plugin:nobody")
        text, tone = shell.notices[-1]
        assert tone == "error" and "nobody" in text
        assert entry.agent.plugins.is_enabled("limiter")


async def test_the_menu_offers_what_a_module_has(tmp_path):
    async with _shown(tmp_path, choices=["toggle", None]) as (shell, modules, entry):
        await modules.menu(entry, "tool:lab_query")
        assert shell.menus == [["toggle"]]
        assert entry.agent.is_tool_enabled("lab_query") is False
        await modules.menu(entry, "plugin:limiter")
        assert shell.menus[-1] == ["toggle", "options"]


async def test_only_what_was_changed_is_sent_and_a_refusal_names_its_field(
    tmp_path, monkeypatch
):
    async with _shown(tmp_path, answers=[{"names": "a, c"}, {"names": ""}]) as (
        shell,
        modules,
        entry,
    ):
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


async def test_options_without_a_schema_are_one_json_field(tmp_path, monkeypatch):
    async with _shown(
        tmp_path, answers=[{"options": "{"}, {"options": '{"a": 2}'}]
    ) as (shell, modules, entry):
        sent = []

        class _Service:
            async def get_module_options(self, cid, kind, name):
                return {"schema": {}, "options": {"a": 1}}

            async def set_module_options(self, cid, kind, name, values):
                sent.append(values)

            async def list_modules(self, cid):
                return []

        monkeypatch.setattr(shell.engine, "remote_service", _Service(), raising=False)
        await modules.options(entry, "plugin:limiter")
        [field] = shell.form[1]
        assert field["label"] == "options (json)" and field["value"] == '{"a": 1}'
        assert shell.wrong[0]["options"].startswith("not JSON")
        assert sent == [{"a": 2}]


async def test_a_guard_that_is_on_tells_what_it_does_not_hold(tmp_path):
    async with _shown(tmp_path) as (_, modules, entry):
        plugins = entry.agent.plugins
        plugins.register(SandboxPlugin())
        await modules.load("alice")
        told = [row for row in modules.rows(entry, (PLUGIN,)) if row.faint]
        assert "MCP servers" in {row.label for row in told}
        assert not any(row.action for row in told)
        plugins.disable("sandbox")
        await modules.load("alice")
        assert not [row for row in modules.rows(entry, (PLUGIN,)) if row.faint]


async def test_tools_of_a_browser_that_is_not_on_stand_below_the_reason(tmp_path):
    async with _shown(tmp_path, load=False) as (_, modules, entry):
        plugins = entry.agent.plugins
        if plugins.get_plugin("browser") is None:
            plugins.register(BrowserPlugin())
        entry.agent.refresh_plugin_tools()
        await modules.load("alice")
        rows = modules.rows(entry, TOOLS)
        at = next(i for i, row in enumerate(rows) if row.label == "Browser")
        assert "not turned on" in rows[at].detail
        assert rows[at].action == "page:computer"
        assert rows[at + 1].label.strip().startswith("browser_")
        # with an option of its own that says no, the switch for all changes nothing
        plugins.set_plugin_options("browser", {"use": "off"})
        await modules.load("alice")
        [head] = [r for r in modules.rows(entry, TOOLS) if r.label == "Browser"]
        assert "not turned on" not in head.detail and not head.action


async def test_a_server_is_added_switched_given_to_the_session_and_removed(tmp_path):
    choices = ["creature", "again", "whose", "session", "remove"]
    async with _shown(tmp_path, choices=choices) as (shell, modules, entry):
        servers = shell.page.servers

        def said():
            [row] = modules.rows(entry, (SERVER,))
            return row.on, row.detail

        async def pasted():
            return [{"name": "notes", "command": "no-such-program"}]

        await entry.creature.start()
        shell.config_edit = SimpleNamespace(pasted_servers=pasted)
        assert modules.rows(entry, (SERVER,)) == []
        await servers.add(entry)
        assert shell.notices[-1] == ("notes added · only this one", "success")
        there = entry.agent.mcp_inventory
        await wait_until(lambda: there()[0]["status"] == "failed", what="the answer")
        await modules.load("alice")
        assert said()[0] is True and said()[1].startswith("only this one · ")
        assert "no-such-program" in said()[1]
        await modules.toggle(entry, "mcp:notes")
        assert said() == (False, "only this one")
        await modules.toggle(entry, "mcp:notes")
        await wait_until(lambda: there()[0]["status"] == "failed", what="the answer")
        await modules.load("alice")
        await servers.menu(entry, "notes")
        await servers.menu(entry, "notes")
        assert said()[1].startswith("this conversation · ")
        assert shell.menus[-1][-1] == "everyone"
        await servers.menu(entry, "notes")
        assert modules.rows(entry, (SERVER,)) == []
