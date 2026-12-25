"""The ``computer`` plugin: choosing a place is the switch; sessions end with it."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.plugins.computer import plugin as module
from kohakuterrarium.builtins.plugins.computer.command import ComputerCommand
from kohakuterrarium.builtins.plugins.computer.plugin import (
    PROMPT,
    TOOL_NAMES,
    ComputerPlugin,
)
from kohakuterrarium.computer.desks import kept_desks
from kohakuterrarium.computer.errors import PlaceUnavailableError, ScreenLostError
from kohakuterrarium.computer.settings import save_settings
from kohakuterrarium.llm import senses
from kohakuterrarium.llm.model_registry import VendorModel
from tests.helpers.fake_computer import FakePlace


@pytest.fixture(autouse=True)
def places(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "home"))
    known = {name: FakePlace(name) for name in ("desk.one", "desk.two")}
    monkeypatch.setattr(module, "known_places", lambda: dict(known))
    return known


def context(tmp_path, session_id="saved-1", model="", engine=None):
    store = SimpleNamespace(meta={"session_id": session_id}) if session_id else None
    saved: dict = {}
    return SimpleNamespace(
        agent_name="alice",
        get_state=saved.get,
        set_state=saved.__setitem__,
        session_store=store,
        host_agent=None,
        creature=SimpleNamespace(called="alice", working_dir=tmp_path),
        host_agent=SimpleNamespace(llm=SimpleNamespace(model=model)),
        environment={"terrarium_engine": engine} if engine else None,
    )


@pytest.fixture
async def plugin(tmp_path):
    plugin = ComputerPlugin()
    await plugin.on_load(context(tmp_path))
    return plugin


HERE = SimpleNamespace(host_agent=None)


def shown(plugin) -> tuple:
    visibility = plugin.get_tool_visibility(None)
    hidden = visibility.hidden_tools if visibility else frozenset()
    return hidden, plugin.get_prompt_content(HERE), bool(plugin.runtime_services(None))


async def test_choosing_a_place_turns_it_on_for_a_running_creature(plugin):
    assert shown(plugin) == (TOOL_NAMES, None, False)
    save_settings({"places": ["desk.one"]})
    hidden, prompt, service = shown(plugin)
    assert (hidden, service) == (frozenset(), True)
    assert prompt.startswith(PROMPT)
    assert prompt.endswith("- `desk.one`: a desktop made of values")
    save_settings({"places": []})
    assert shown(plugin) == (TOOL_NAMES, None, False)


@pytest.mark.parametrize(
    ("standing", "fresh"),
    [("shared", False), ("limited", True), ("own", True), ("apart", True)]
    + [("closed", None), ("missing", None), (None, None)],
)
async def test_websites_open_with_the_logins_its_browser_tools_have(
    places, tmp_path, standing, fresh
):
    """Without them the creature gets no logins by way of the computer."""
    save_settings({"places": ["desk.one"]})
    tools = SimpleNamespace(standing=lambda: standing) if standing else None
    agent = SimpleNamespace(
        plugins=SimpleNamespace(get_plugin={"browser": tools}.get), account_dir=None
    )
    plugin = ComputerPlugin()
    here = context(tmp_path)
    here.host_agent = agent
    await plugin.on_load(here)
    await plugin.session().look()
    (desk,) = places["desk.one"].asked.values()
    opens = desk.browser()
    assert (opens.fresh if opens else None) is fresh


async def test_a_place_this_version_does_not_know_is_no_place(plugin):
    save_settings({"places": ["desk.of.the.future"]})
    assert shown(plugin)[0] == TOOL_NAMES


async def test_one_creature_may_have_its_own_places(tmp_path):
    save_settings({"places": ["desk.one"]})
    own = ComputerPlugin({"places": ["desk.two"]})
    await own.on_load(context(tmp_path))
    assert own.places() == ("desk.two",)
    with pytest.raises(PlaceUnavailableError, match="there are desk.two"):
        own.session("desk.one")


async def test_a_host_that_shares_nothing_gives_no_computer(tmp_path):
    save_settings({"places": ["desk.one"]})
    plugin = ComputerPlugin()
    engine = SimpleNamespace(host_resources=False)
    await plugin.on_load(context(tmp_path, engine=engine))
    assert shown(plugin) == (TOOL_NAMES, None, False)


async def test_the_desk_reaches_what_the_settings_say(plugin, places, tmp_path):
    save_settings({"places": ["desk.one", "desk.two"], "network": False})
    first = plugin.session()
    assert first is plugin.session("desk.one") is not plugin.session("desk.two")
    assert (first.desk.folder, first.desk.network) == (tmp_path, False)
    assert (first.desk.session, first.desk.creature) == ("saved-1", "alice")
    save_settings({"project_folder": False})
    other = ComputerPlugin()
    await other.on_load(context(tmp_path))
    assert other.session().desk.folder is None


async def test_a_saved_session_keeps_its_desk_and_an_unsaved_one_does_not(
    places, tmp_path
):
    save_settings({"places": ["desk.one"]})
    for session_id, kept in (("saved-1", 1), ("", 0)):
        plugin = ComputerPlugin()
        await plugin.on_load(context(tmp_path, session_id=session_id))
        await plugin.session().look()
        await plugin.on_agent_stop()
        assert places["desk.one"].running == set()
        assert len(places["desk.one"].desktops) == kept
        for desk in await places["desk.one"].desks():
            await places["desk.one"].remove(desk.id)


async def test_a_session_saved_later_keeps_the_desk_begun_without_it(places, tmp_path):
    save_settings({"places": ["desk.one"]})
    plugin, here = ComputerPlugin(), context(tmp_path, session_id="")
    await plugin.on_load(here)
    first = plugin.session()
    await first.look()
    here.session_store = SimpleNamespace(meta={"session_id": "saved-2"})
    await plugin.on_session_attach()
    assert plugin.session() is first
    (desk,) = await kept_desks([places["desk.one"]])
    assert (desk.session, desk.creature) == ("saved-2", "alice")
    await plugin.on_agent_stop()
    assert len(places["desk.one"].desktops) == 1


async def test_a_name_that_is_free_again_does_not_get_the_old_desk(places, tmp_path):
    """alice moved to another session; a new alice of this one starts afresh."""
    save_settings({"places": ["desk.one"]})
    moved, there = ComputerPlugin(), context(tmp_path)
    await moved.on_load(there)
    await moved.session().look()
    there.session_store.meta["session_id"] = "saved-2"
    await moved.on_session_attach()
    new = ComputerPlugin()
    await new.on_load(context(tmp_path))
    await new.session().look()
    found = await kept_desks([places["desk.one"]])
    assert sorted(desk.session for desk in found) == ["saved-1", "saved-2"]


async def test_a_lost_desk_of_an_unsaved_session_is_removed_too(places, tmp_path):
    save_settings({"places": ["desk.one"]})
    plugin = ComputerPlugin()
    await plugin.on_load(context(tmp_path, session_id=""))
    await plugin.session().look()
    (desktop,) = places["desk.one"].desktops.values()
    desktop.lost = True
    await plugin.on_agent_stop()
    assert places["desk.one"].desktops == {}


async def test_a_computer_without_a_connection_is_shut_down_too(plugin, places):
    save_settings({"places": ["desk.one"]})
    await plugin.session().look()
    places["desk.one"].desktop.lost = True
    with pytest.raises(ScreenLostError):
        await plugin.session().look()
    assert len(places["desk.one"].running) == 1
    await plugin.on_agent_stop()
    assert places["desk.one"].running == set()


async def test_the_users_panel_goes_on_with_a_creature_that_starts_again(
    places, tmp_path
):
    """The panel keeps the session it was opened on."""
    save_settings({"places": ["desk.one"]})
    plugin, here = ComputerPlugin(), context(tmp_path)
    await plugin.on_load(here)
    shown = plugin.session()
    await shown.look()
    await plugin.on_agent_stop()
    await plugin.on_unload()
    with pytest.raises(PlaceUnavailableError, match="creature is stopped"):
        await shown.viewer()
    assert places["desk.one"].running == set() and not shown.running
    save_settings({"network": False})
    await plugin.on_load(here)
    await plugin.session().look()
    assert shown.running and not shown.desk.network
    await plugin.on_agent_stop()
    assert places["desk.one"].running == set()


async def test_a_new_answer_of_the_model_raises_the_round(plugin):
    save_settings({"places": ["desk.one"]})
    session = plugin.session()
    assert await plugin.pre_llm_call([]) is None
    assert session.round == 1


def facts_of(*kinds) -> VendorModel:
    return VendorModel(None, None, kinds, (), (), ())


@pytest.mark.parametrize(
    ("facts", "sees"),
    [
        (None, True),
        (facts_of(), True),
        (facts_of("text", "image"), True),
        (
            facts_of(
                "text",
            ),
            False,
        ),
    ],
)
async def test_only_a_model_known_to_be_blind_gets_words(
    monkeypatch, tmp_path, facts, sees
):
    monkeypatch.setattr(senses, "known_model", lambda model: facts)
    plugin = ComputerPlugin()
    await plugin.on_load(context(tmp_path, model="m"))
    assert plugin.sees is sees


class TestCommand:
    async def run(self, plugin, args):
        return await ComputerCommand(plugin).execute(args, None)

    async def test_it_lists_resets_and_deletes_desks(self, plugin, places):
        save_settings({"places": ["desk.one"]})
        assert (await self.run(plugin, "")).output == "No desktop is kept."
        await plugin.session().look()
        (desk,) = places["desk.one"].desktops
        listed = (await self.run(plugin, "list")).output
        assert listed == f"{desk}  alice  running  2 MB  session saved-1"
        before = places["desk.one"].desktop
        assert (await self.run(plugin, "reset")).error is None
        await plugin.session().look()
        assert places["desk.one"].desktop is not before
        gone = await self.run(plugin, f"delete {desk}")
        assert "is deleted" in gone.output and places["desk.one"].desktops == {}

    @pytest.mark.parametrize("args", ["delete", "delete nothing", "dance"])
    async def test_a_wrong_word_changes_nothing(self, plugin, places, args):
        save_settings({"places": ["desk.one"]})
        await plugin.session().look()
        assert (await self.run(plugin, args)).error
        assert len(places["desk.one"].desktops) == 1

    async def test_reset_without_a_place_says_so(self, plugin):
        assert "no computer is chosen" in (await self.run(plugin, "reset")).error
