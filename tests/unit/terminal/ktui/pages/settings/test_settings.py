"""Unit tests for :mod:`kohakuterrarium.terminal.ktui.pages.settings.settings`: what the list
says, where the keys are, and what they do, over real creatures and a real configuration.
"""

from contextlib import asynccontextmanager

import pytest
from rich.cells import cell_len

from kohakuterrarium.terminal.ktui.keys.stack import MAIN, Place
from kohakuterrarium.terminal.ktui.models.sources import LocalModels
from kohakuterrarium.terminal.ktui.pages.settings.rows import (
    Choice,
    Row,
    item,
    label_cells,
    whole,
)
from kohakuterrarium.terminal.ktui.pages.settings.sections import SECTIONS
from kohakuterrarium.terminal.ktui.settings.edit import ConfigEdit
from kohakuterrarium.studio.identity import node_settings as node
from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.llm.codex.image.budget import global_image_count
from kohakuterrarium.llm.pictures.choice import get_picture_model, set_picture_model
from kohakuterrarium.llm.profiles.api_keys import local_key_list, save_api_key
from kohakuterrarium.llm.profiles.removal import delete_backend
from kohakuterrarium.llm.profiles.compaction.idle import get_compact_when_idle
from kohakuterrarium.llm.profiles.compaction.model import get_compact_model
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
from tests.helpers.terminal.ktui_settings import hosted, inside

SECRET = "sk-proj-0123456789abcdefghij"


@asynccontextmanager
async def _shown(tmp_path, place=None, **shell):
    engine, made = await hosted(tmp_path, **shell)
    try:
        made.page.show(place or Place(page="settings"))
        await made.settle()
        yield made, made.page
    finally:
        await engine.shutdown()


async def _choose(shell, page, row):
    """A click goes to a row, the next one uses it."""
    for _ in range(2):
        page.picked(page._tree.id, row.key)
    await shell.settle()


def _press(page):
    page.picked(page._tree.id, page.row().key)


async def _enter(shell, page):
    _press(page)
    await shell.settle()


async def test_w_goes_to_the_next_creature_and_changes_only_that_one(tmp_path):
    async with _shown(
        tmp_path, inside("tools", "module:tool:info"), names=("alice", "bob")
    ) as (shell, page):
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


async def test_a_model_is_used_by_the_creature_shown_not_the_focused_one(
    tmp_path, monkeypatch
):
    save_api_key("openai", SECRET)
    async with _shown(tmp_path, inside("model"), names=("alice", "bob")) as (
        shell,
        page,
    ):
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


async def test_a_preset_without_its_provider_is_listed_as_such(tmp_path):
    save_backend(LLMBackend("relay", "openai"))
    save_profile(LLMPreset("fast", "m1", "relay"))
    delete_backend("relay")
    async with _shown(tmp_path, inside("model")) as (shell, page):
        rows = page._rows()
        at = [r.label for r in rows].index("their provider is gone")
        assert rows[at].head and rows[at + 1].label == "relay/fast"
        assert not rows[at + 1].action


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
    async with _shown(tmp_path, Place(page="settings", item="look")) as (shell, page):
        assert not asked, "nobody looks at models yet"
        page.show(inside("model"))
        await shell.settle()
        rows = page._rows()
        head = next(i for i, r in enumerate(rows) if r.label == "acme · all")
        listed, again = rows[head + 1 : head + 3]
        assert (listed.action, listed.enter) == ("offer:acme/m", "use it")
        await _choose(shell, page, again)
        assert asked.count(("acme", True)) == 1
        await _choose(shell, page, listed)
        assert shell.notices[-1] == ("alice uses acme/m", "success")
        assert load_presets()[("acme", "m")].model == "m"


async def test_the_older_models_are_one_row_until_it_is_opened(tmp_path):
    save_api_key("openai", SECRET)
    async with _shown(tmp_path, inside("model")) as (shell, page):

        def offered():
            return {r.key for r in page._rows() if r.enter == "use it"}

        few = offered()
        more = next(r for r in page._rows() if r.action == "more:openai")
        await _choose(shell, page, more)
        assert offered() > few
        assert page.row().key in offered() - few
        assert more.key not in {r.key for r in page._rows()}


async def test_the_models_of_every_creature_are_chosen_in_one_section(tmp_path):
    save_api_key("openai", SECRET)
    async with _shown(tmp_path, inside("models")) as (shell, page):
        ids = [f"{p}/{m}" for p, m in get_all_presets() if p == "openai"][:2]
        shell.choices += [ids[0], "other", ids[1], "own"]
        assert "enter:choose" in page.can()
        for kept, wanted in (
            (get_default_model, ids[0]),
            (get_compact_model, ids[1]),
            (get_compact_model, ""),
        ):
            await _enter(shell, page)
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
            await _enter(shell, page)
            said.append((page.row().detail, get_compact_when_idle()))
        on = ("from 150,000 tokens on", 150_000)
        assert said == ["off", on, on[0], ("off", 0)]
        assert [list(wrong) for wrong in shell.wrong] == [["tokens"]]


async def test_the_model_that_draws_is_chosen_for_all_and_for_one(tmp_path):
    nano, lite = "gemini/gemini-nano-banana-3", "gemini/gemini-3.1-flash-lite-image"
    async with _shown(tmp_path, inside("models", "model:pictures")) as (shell, page):
        # No service is named as signed in while there is none.
        assert page.row().detail.startswith("none yet")
        save_api_key("gemini", SECRET)
        page.reload()
        assert page.row().detail.startswith("the one you are signed in to")
        shell.choices += [nano]
        await _enter(shell, page)
        assert get_picture_model() == nano and nano in page.row().detail
        # Those without a key are not offered here.
        assert not [one for one in shell.menus[0] if one.startswith("openai/")]

        # A creature without the tool has no such row.
        page.show(inside("model"))
        await shell.settle()
        assert "Model for pictures" not in [row.label for row in page._rows()]
        agent = shell.entries["alice"].agent
        agent.add_tool(get_builtin_tool("image_gen"))
        save_api_key("gemini", "")
        set_picture_model("")
        page.reload()
        await shell.settle()
        [row] = [row for row in page._rows() if row.label == "Model for pictures"]
        assert row.detail == "none yet"
        save_api_key("gemini", SECRET)
        set_picture_model(nano)
        page.reload()
        await shell.settle()
        [row] = [row for row in page._rows() if row.label == "Model for pictures"]
        assert "as in Settings" in row.detail
        shell.choices += [lite, "last", "2"]
        for said in ("chosen in this conversation", "go along: 2"):
            await _choose(shell, page, row)
            [row] = [row for row in page._rows() if row.label == "Model for pictures"]
            assert said in row.detail
        assert agent.registry.get_tool("image_gen").model == lite
        assert get_picture_model() == nano


async def test_what_holds_for_every_creature_is_switched_or_set_in_a_form(tmp_path):
    async with _shown(tmp_path, inside("behaviour", "switch:asking")) as (shell, page):
        # space and enter do the same to a switch
        for press in (lambda: page.key("switch"), lambda: _press(page)):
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
            await _enter(shell, page)
            said[action] = page.row().detail
        assert load_settings() == SpawnSettings(8, 0.25)
        assert said["spawning:"].endswith("8, 2, 0")
        assert session_summary.load_settings().every_n_turns == 3
        assert global_image_count() == 20
        assert [list(wrong) for wrong in shell.wrong] == [["every_n_turns"], ["count"]]


async def test_what_kt_itself_does_is_set_in_one_section(tmp_path, monkeypatch):
    monkeypatch.delenv("KT_NODE_PROCESS", raising=False)
    async with _shown(tmp_path, inside("KT itself", "logs:")) as (shell, page):
        shell.answers += [{"keep_days": "soon"}, {"keep_days": "0"}]
        await _enter(shell, page)
        assert list(shell.wrong[0]) == ["keep_days"]
        assert log_files.load_settings().keep_days == 0
        assert page.row().detail == "all are kept"
        page.show(inside("KT itself", "switch:process"))
        before = node.load_settings().process
        page.key("switch")
        await shell.settle()
        assert node.load_settings().process != before
        assert page.row().on is (before != node.SEPARATE)


async def test_a_key_is_never_shown_whole(tmp_path):
    save_api_key("openai", SECRET)
    async with _shown(tmp_path) as (shell, page):
        drawn = []
        for section in SECTIONS:
            page.show(inside(section.id))
            drawn.append(repr(page._tree.props) + page.frame.said)
        text = "\n".join(drawn)
        assert "sk-p…ghij" in text and SECRET not in text and SECRET[6:20] not in text
        assert page.frame.values["providers"].startswith("1 of ")


async def test_the_keys_of_a_provider_are_changed_in_a_list(tmp_path):
    save_backend(LLMBackend("acme", "openai", "http://127.0.0.1:9/v1"))
    save_api_key("acme", SECRET)

    def keys():
        return [(key.name, key.secret) for key in local_key_list("acme").keys]

    async with _shown(tmp_path) as (shell, _):
        edit = ConfigEdit(shell)
        shell.choices += ["keys", "add:", "sk-second", "", "add:", "sk-third", "Team"]
        shell.choices += [None]
        await edit.provider("acme")
        shell.drop_unrun()
        assert keys() == [("", SECRET), ("Key 2", "sk-second"), ("Team", "sk-third")]
        assert "rotate:" in shell.menus[-1] and SECRET not in repr(shell.menus)
        first, second, third = (key.id for key in local_key_list("acme").keys)
        shell.choices += ["keys", third, "first", second, "name", "Mine"]
        shell.choices += [first, "key", "sk-other", second, "remove", "rotate:", None]
        await edit.provider("acme")
        assert keys() == [("Team", "sk-third"), ("", "sk-other")]
        assert not local_key_list("acme").rotate


async def test_secret_looking_variables_are_left_out(tmp_path, monkeypatch):
    monkeypatch.setenv("KTUI_PLAIN", "seen")
    monkeypatch.setenv("KTUI_API_TOKEN", "hidden-value")
    async with _shown(tmp_path, inside("environment")) as (shell, page):
        rows = {r.label: r.detail for r in page._rows()}
        assert rows["KTUI_PLAIN"] == "seen"
        assert "KTUI_API_TOKEN" not in rows and "hidden-value" not in rows.values()


async def test_a_folder_that_is_not_there_is_refused_in_the_form(tmp_path):
    async with _shown(
        tmp_path,
        inside("folder"),
        answers=[{"path": str(tmp_path / "nope")}, {"path": str(tmp_path)}],
    ) as (shell, page):
        page.picked(page._tree.id, "folder")
        await shell.settle()
        assert "does not exist" in shell.wrong[0]["path"]
        assert str(shell.focused.agent.workspace.get()) == str(tmp_path)
        assert page.row().detail == str(tmp_path)


async def test_a_creature_is_told_something_at_set_times_until_that_is_removed(
    tmp_path,
):
    async with _shown(
        tmp_path,
        inside("triggers"),
        answers=[
            {"when": "soon", "prompt": ""},
            {"when": "hourly 15", "prompt": "Read your rules."},
            {"when": "daily 09:00 on mon"},
        ],
        choices=["edit", "delete"],
    ) as (shell, page):
        manager = shell.focused.agent.trigger_manager

        def times():
            return [
                (one.daily_at, one.hourly_at, one.days, one.prompt)
                for one in manager.sources()
            ]

        await _enter(shell, page)
        assert set(shell.wrong[0]) == {"when", "prompt"}
        assert times() == [(None, 15, None, "Read your rules.")]
        for left in ([("09:00", None, ["mon"], "Read your rules.")], []):
            page.show(inside("triggers", f"time:{manager.list()[0].trigger_id}"))
            await _enter(shell, page)
            assert times() == left


async def test_what_changes_elsewhere_is_followed_and_a_form_is_not_drawn_over(
    tmp_path,
):
    async with _shown(tmp_path, Place(page="settings", item="cost")) as (shell, page):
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


async def test_a_section_that_cannot_be_read_does_not_take_the_page_down(
    tmp_path, monkeypatch
):
    async with _shown(tmp_path) as (shell, page):

        def broken(group):
            raise OSError("no such disk")

        monkeypatch.setattr(shell.settings, "items_of", broken)
        page.reload()
        assert page.frame.values["mcp"] == "?" and page.frame.values["tools"] != "?"
        page.show(inside("mcp"))
        assert "no such disk" in page.row().label


async def test_the_keys_move_between_the_list_and_the_rows(tmp_path):
    async with _shown(tmp_path) as (shell, page):
        page.key("up")
        assert page.at == SECTIONS[0].id
        page.key("down")
        assert page.at == SECTIONS[1].id
        for _ in range(2):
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
