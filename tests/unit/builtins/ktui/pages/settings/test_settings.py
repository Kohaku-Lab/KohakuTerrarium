"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.pages.settings.settings`: what the list
says, where the keys are, and what they do, over real creatures and a real configuration.
"""

import pytest
from rich.cells import cell_len

from kohakuterrarium.builtins.ktui.keys.stack import MAIN, Place
from kohakuterrarium.builtins.ktui.models.sources import LocalModels
from kohakuterrarium.builtins.ktui.pages.settings.rows import (
    Choice,
    Row,
    item,
    label_cells,
    whole,
)
from kohakuterrarium.builtins.ktui.pages.settings.sections import SECTIONS
from kohakuterrarium.laboratory.node import settings as node
from kohakuterrarium.llm.codex.image.budget import global_image_count
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.removal import delete_backend
from kohakuterrarium.llm.profiles.compact_idle import get_compact_when_idle
from kohakuterrarium.llm.profiles.compact_model import get_compact_model
from kohakuterrarium.llm.profiles.resolve import (
    get_all_presets,
    get_default_model,
    load_presets,
    save_backend,
    save_profile,
)
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset
from kohakuterrarium.studio.identity import session_summary
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.terrarium.spawn.settings import SpawnSettings, load_settings
from kohakuterrarium.utils import log_files
from tests.helpers.ktui_settings import hosted, inside

SECRET = "sk-proj-0123456789abcdefghij"


async def _shown(tmp_path, place=None, **shell):
    engine, made = await hosted(tmp_path, **shell)
    made.page.show(place or Place(page="settings"))
    await made.settle()
    return engine, made, made.page


async def test_the_list_says_every_value_without_opening_anything(tmp_path):
    engine, shell, page = await _shown(tmp_path)
    try:
        values = page.frame.values
        assert list(values) == [s.id for s in SECTIONS]
        assert values["plugins"].endswith("on") and int(values["tools"]) > 2
        assert values["triggers"] == "none" and values["cost"] == "nothing yet"
        assert values["look"] == "terminal"
        assert "…" not in values.values(), "all read"
        assert page.can() == {"find", "enter:open"}
    finally:
        await engine.shutdown()


async def test_space_switches_the_plugin_of_the_running_creature(tmp_path):
    engine, shell, page = await _shown(tmp_path, inside("plugins"))
    try:
        page._rows_at["plugins"] = "module:plugin:limiter"
        assert {"switch", "enter:options"} <= page.can()
        before = page.frame.values["plugins"]
        page.key("switch")
        await shell.settle()
        assert not shell.focused.agent.plugins.is_enabled("limiter")
        assert page.row().on is False and page.frame.values["plugins"] != before
        # on the list the same key does nothing
        page.key("tab")
        page.key("switch")
        assert not shell.tasks and "switch" not in page.can()
    finally:
        await engine.shutdown()


async def test_w_goes_to_the_next_creature_and_changes_only_that_one(tmp_path):
    engine, shell, page = await _shown(
        tmp_path, inside("tools", "module:tool:info"), names=("alice", "bob")
    )
    try:
        assert page._title.props["value"] == "Tools for alice"
        page.key("whose")
        await shell.settle()
        assert page._title.props["value"] == "Tools for bob"
        assert page.row().label == "info", "the same row"
        page.key("switch")
        await shell.settle()
        assert not shell.entries["bob"].agent.is_tool_enabled("info")
        assert shell.entries["alice"].agent.is_tool_enabled("info")
        page.show(inside("providers"))
        assert "whose" not in page.can(), "not one creature's"
        # opened again it starts at the conversation's creature
        page.hide()
        page.show(Place(page="settings"))
        assert page.entry() is shell.focused
        # one that leaves is not kept
        page.target = "bob"
        del shell.entries["bob"]
        page.refresh()
        assert page.entry() is shell.focused
        await shell.settle()
    finally:
        await engine.shutdown()


async def test_a_model_is_used_by_the_creature_shown_not_the_focused_one(
    tmp_path, monkeypatch
):
    save_api_key("openai", SECRET)
    engine, shell, page = await _shown(
        tmp_path, inside("model"), names=("alice", "bob")
    )
    try:
        asked = []
        for name, entry in shell.entries.items():

            async def command(text, name=name):
                asked.append((name, text))

            monkeypatch.setattr(entry.agent, "_try_slash_command_text", command)
        page.key("whose")
        await shell.settle()
        row = [r for r in page._rows() if r.enter == "use it"][1]
        page.picked(page._tree.id, row.key)
        assert not shell.tasks, "a click on another row only goes there"
        page.picked(page._tree.id, row.key)
        await shell.settle()
        model = row.action.partition(":")[2]
        assert asked == [("bob", f"/model {model}")] and not shell.commands
    finally:
        await engine.shutdown()


async def test_a_preset_without_its_provider_is_listed_as_such(tmp_path):
    save_backend(LLMBackend("relay", "openai"))
    save_profile(LLMPreset("fast", "m1", "relay"))
    delete_backend("relay")
    engine, shell, page = await _shown(tmp_path, inside("model"))
    try:
        rows = page._rows()
        at = [r.label for r in rows].index("their provider is gone")
        assert rows[at].head and rows[at + 1].label == "relay/fast"
        assert not rows[at + 1].action
    finally:
        await engine.shutdown()


async def test_a_providers_own_models_come_after_the_presets(tmp_path, monkeypatch):
    save_backend(LLMBackend(name="acme", backend_type="openai", base_url="http://x/v1"))
    save_api_key("acme", SECRET)
    row = {"id": "m", "name": "m", "has_preset": False}
    row["preset"] = {"provider": "acme", "name": "m", "model": "m"}
    answers = {"acme": [row]}
    asked = []

    async def offered(self, provider, **how):
        asked.append((provider, how.get("refresh")))
        return {"models": answers.get(provider, [])}

    monkeypatch.setattr(LocalModels, "offered", offered)
    engine, shell, page = await _shown(tmp_path, Place(page="settings", item="look"))
    try:
        assert not asked, "nobody looks at models yet"
        page.show(inside("model"))
        await shell.settle()
        rows = page._rows()
        head = next(i for i, r in enumerate(rows) if r.label == "acme · all")
        listed, again = rows[head + 1 : head + 3]
        assert (listed.action, listed.enter) == ("offer:acme/m", "use it")
        page.picked(page._tree.id, again.key)
        page.picked(page._tree.id, again.key)
        await shell.settle()
        assert asked.count(("acme", True)) == 1
        page.picked(page._tree.id, listed.key)
        page.picked(page._tree.id, listed.key)
        await shell.settle()
        assert shell.notices[-1] == ("alice uses acme/m", "success")
        assert load_presets()[("acme", "m")].model == "m"
    finally:
        await engine.shutdown()


async def test_the_older_models_are_one_row_until_it_is_opened(tmp_path):
    save_api_key("openai", SECRET)
    engine, shell, page = await _shown(tmp_path, inside("model"))
    try:

        def offered():
            return {r.key for r in page._rows() if r.enter == "use it"}

        few = offered()
        more = next(r for r in page._rows() if r.action == "more:openai")
        page.picked(page._tree.id, more.key)
        page.picked(page._tree.id, more.key)
        await shell.settle()
        assert offered() > few
        assert page.row().key in offered() - few
        assert more.key not in {r.key for r in page._rows()}
    finally:
        await engine.shutdown()


async def test_the_models_of_every_creature_are_chosen_in_one_section(tmp_path):
    save_api_key("openai", SECRET)
    engine, shell, page = await _shown(tmp_path, inside("models"))
    try:
        ids = [f"{p}/{m}" for p, m in get_all_presets() if p == "openai"][:2]
        shell.choices += [ids[0], "other", ids[1], "own"]
        assert "enter:choose" in page.can()
        for kept, wanted in (
            (get_default_model, ids[0]),
            (get_compact_model, ids[1]),
            (get_compact_model, ""),
        ):
            page.picked(page._tree.id, page.row().key)
            await shell.settle()
            assert kept() == wanted
            page.show(inside("models", "model:compaction"))
        assert get_default_model() == ids[0]
        assert page.frame.values["models"] in ids[0]
        # From how many tokens on idle conversations are compacted: off at first.
        shell.answers += [{"tokens": "many"}, {"tokens": "150000"}, {"tokens": "0"}]
        said = []
        for _ in range(2):
            page.show(inside("models", "idle:"))
            said.append(page.row().detail)
            _enter(page)
            await shell.settle()
            said.append((page.row().detail, get_compact_when_idle()))
        on = ("from 150,000 tokens on", 150_000)
        assert said == ["off", on, on[0], ("off", 0)]
        assert [list(wrong) for wrong in shell.wrong] == [["tokens"]]
    finally:
        await engine.shutdown()


async def test_what_holds_for_every_creature_is_switched_or_set_in_a_form(tmp_path):
    engine, shell, page = await _shown(tmp_path, inside("behaviour", "switch:asking"))
    try:
        # space and enter do the same to a switch
        for press in (lambda: page.key("switch"), lambda: _enter(page)):
            before = approvals.asks()
            assert page.row().on is before and "switch" in page.can()
            press()
            await shell.settle()
            assert approvals.asks() is (not before) and page.row().on is not before
        said = {}
        for action, *answers in (
            ("spawning:", {"first": "8", "ratio": "0.25"}),
            ("summaries:", {"every_n_turns": "0"}, {"every_n_turns": "3"}),
            ("pictures:", {"count": "many"}, {"count": "20"}),
        ):
            shell.answers += answers
            page.show(inside("behaviour", action))
            _enter(page)
            await shell.settle()
            said[action] = page.row().detail
        assert load_settings() == SpawnSettings(8, 0.25)
        assert said["spawning:"].endswith("8, 2, 0")
        assert session_summary.load_settings().every_n_turns == 3
        assert global_image_count() == 20
        assert [list(wrong) for wrong in shell.wrong] == [["every_n_turns"], ["count"]]
    finally:
        await engine.shutdown()


def _enter(page):
    page.picked(page._tree.id, page.row().key)


async def test_what_kt_itself_does_is_set_in_one_section(tmp_path, monkeypatch):
    monkeypatch.delenv("KT_NODE_PROCESS", raising=False)
    engine, shell, page = await _shown(tmp_path, inside("KT itself", "logs:"))
    shell.answers += [{"keep_days": "soon"}, {"keep_days": "0"}]
    try:
        _enter(page)
        await shell.settle()
        assert list(shell.wrong[0]) == ["keep_days"]
        assert log_files.load_settings().keep_days == 0
        assert page.row().detail == "all are kept"
        page.show(inside("KT itself", "switch:process"))
        before = node.load_settings().process
        page.key("switch")
        await shell.settle()
        assert node.load_settings().process != before
        assert page.row().on is (before != node.SEPARATE)
    finally:
        await engine.shutdown()


async def test_a_key_is_never_shown_whole(tmp_path):
    save_api_key("openai", SECRET)
    engine, shell, page = await _shown(tmp_path)
    try:
        drawn = []
        for section in SECTIONS:
            page.show(inside(section.id))
            drawn.append(repr(page._tree.props) + page.frame.said)
        text = "\n".join(drawn)
        assert "sk-p…ghij" in text and SECRET not in text and SECRET[6:20] not in text
        assert page.frame.values["providers"].startswith("1 of ")
    finally:
        await engine.shutdown()


async def test_secret_looking_variables_are_left_out(tmp_path, monkeypatch):
    monkeypatch.setenv("KTUI_PLAIN", "seen")
    monkeypatch.setenv("KTUI_API_TOKEN", "hidden-value")
    engine, shell, page = await _shown(tmp_path, inside("environment"))
    try:
        rows = {r.label: r.detail for r in page._rows()}
        assert rows["KTUI_PLAIN"] == "seen"
        assert "KTUI_API_TOKEN" not in rows and "hidden-value" not in rows.values()
    finally:
        await engine.shutdown()


async def test_a_folder_that_is_not_there_is_refused_in_the_form(tmp_path):
    engine, shell, page = await _shown(
        tmp_path,
        inside("folder"),
        answers=[{"path": str(tmp_path / "nope")}, {"path": str(tmp_path)}],
    )
    try:
        page.picked(page._tree.id, "folder")
        await shell.settle()
        assert "does not exist" in shell.wrong[0]["path"]
        assert str(shell.focused.agent.workspace.get()) == str(tmp_path)
        assert page.row().detail == str(tmp_path)
    finally:
        await engine.shutdown()


async def test_a_creature_is_told_something_at_set_times_until_that_is_removed(
    tmp_path,
):
    engine, shell, page = await _shown(
        tmp_path,
        inside("triggers"),
        answers=[
            {"when": "soon", "prompt": ""},
            {"when": "hourly 15", "prompt": "Read your rules."},
            {"when": "daily 09:00 on mon"},
        ],
        choices=["edit", "delete"],
    )
    manager = shell.focused.agent.trigger_manager

    def times():
        return [
            (one.daily_at, one.hourly_at, one.days, one.prompt)
            for one in manager.sources()
        ]

    try:
        page.picked(page._tree.id, page.row().key)
        await shell.settle()
        assert set(shell.wrong[0]) == {"when", "prompt"}
        assert times() == [(None, 15, None, "Read your rules.")]
        for left in ([("09:00", None, ["mon"], "Read your rules.")], []):
            page.show(inside("triggers", f"time:{manager.list()[0].trigger_id}"))
            page.picked(page._tree.id, page.row().key)
            await shell.settle()
            assert times() == left
    finally:
        await engine.shutdown()


async def test_what_changes_elsewhere_is_followed_and_a_form_is_not_drawn_over(
    tmp_path,
):
    engine, shell, page = await _shown(tmp_path, Place(page="settings", item="cost"))
    try:
        usage = shell.focused.view.usage
        usage.model = "gpt-4o"
        usage.add({"prompt_tokens": 1_000_000})
        shell.forms.is_open = True
        page.refresh()
        assert page.frame.values["cost"] == "nothing yet"
        shell.forms.is_open = False
        page.refresh()
        assert page.frame.values["cost"] == "$2.50"
        usage.report({"job_id": "j", "prompt_tokens": 10, "covered_tokens": 10})
        page.refresh()
        assert page.frame.values["cost"] == "$2.50 · subscription"
    finally:
        await engine.shutdown()


async def test_find_goes_to_the_row_chosen(tmp_path):
    engine, shell, page = await _shown(tmp_path, choices=["look/theme", None])
    try:
        page.key("find")
        await shell.settle()
        assert "plugins/module:plugin:limiter" in shell.menus[0]
        assert page.at == "look" and page.row().choice.name == "theme"
        page.key("find")
        await shell.settle()
        assert page.at == "look", "closed without a choice"
    finally:
        await engine.shutdown()


async def test_a_section_that_cannot_be_read_does_not_take_the_page_down(
    tmp_path, monkeypatch
):
    engine, shell, page = await _shown(tmp_path)
    try:

        def broken(group):
            raise OSError("no such disk")

        monkeypatch.setattr(shell.settings, "items_of", broken)
        page.reload()
        assert page.frame.values["mcp"] == "?" and page.frame.values["tools"] != "?"
        page.show(inside("mcp"))
        assert "no such disk" in page.row().label
    finally:
        await engine.shutdown()


async def test_the_keys_move_between_the_list_and_the_rows(tmp_path):
    engine, shell, page = await _shown(tmp_path)
    try:
        page.key("up")
        assert page.at == SECTIONS[0].id
        page.key("down")
        page.picked(0, "plugins")
        assert page.place() == Place(page="settings", area="detail", item="plugins")
        first = page.row()
        page.key("down")
        assert page.at == "plugins" and page.row() != first
        page.key("pageup")
        assert page.row() == first
        page.picked(0, "look")
        assert page.place() == Place(page="settings", area=MAIN, item="look")
        page.picked(0, "head:Your KT")
        assert page.at == "look"
    finally:
        await engine.shutdown()


@pytest.mark.parametrize("width", [40, 76, 150])
def test_a_row_fits_and_says_the_rest_below(width):
    row = Row("a_rather_long_plugin_name_for_a_list", "說明 " * 40, action="x", on=True)
    label = label_cells([row], width)
    drawn = item(row, label, width, chosen=True)
    said = 8 + cell_len(drawn["label"]) + 2 + cell_len(drawn["detail"])
    assert width - 2 <= said <= width
    assert len(drawn["icon"]) == 5 and drawn["icon"].endswith("[✓]")
    assert whole(row, label, width) == f"{row.label}: {row.text}"
    assert whole(Row("a", "b"), label, width) == ""


def test_a_choice_goes_round_and_starts_over_from_an_unknown_value():
    choice = Choice("mode", ("a", "b", "c"), "c")
    assert choice.step(1) == "a" and choice.step(-1) == "b"
    assert Choice("mode", ("a", "b"), "gone").step(1) == "b"
