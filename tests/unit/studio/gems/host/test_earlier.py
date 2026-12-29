"""``studio/gems/host/earlier.py``: a Gems that remembers earlier things."""

import asyncio

from kohakuterrarium.packages.bundled import ensure_bundled
from kohakuterrarium.studio.gems.host.earlier import PLUGIN
from tests.helpers.managers.earlier import ship_memory


def _memory(agent):
    """The plugin, and whether it is on."""
    return agent.plugins.get_plugin(PLUGIN), agent.plugins.is_enabled(PLUGIN)


async def test_it_begins_when_its_package_comes_and_is_its_own(
    life, ruby, tmp_path, monkeypatch
):
    host, agent = life.host, ruby.session.creature.agent

    async def wakes():
        life.minds.gem = ["Noted."]
        ruby.wake_now()
        await life.settled()
        await life.pass_time(60)

    # One from before there was this setting does not have it.
    assert ruby.gem.settings.remembers is False
    await host.change("ruby", {"settings": {"remembers": True}})
    await wakes()
    assert agent.plugins.get_plugin(PLUGIN) is None

    ship_memory(tmp_path, monkeypatch)
    await asyncio.to_thread(ensure_bundled, "kt-biome")
    await host.tend()
    plugin, on = _memory(agent)
    own = plugin.get_options()["identity"]
    # It never was on for the memory that a creature has in one project.
    assert on and plugin.on_for == [own] and own.startswith("ruby-")

    # It is told which wakes bring nothing that anybody said.
    await wakes()
    who = {"session": "s", "creature": "Friend", "path": ""}
    news = {"kind": "message", "wake": True, "title": "", "text": "It is raining."}
    ruby.hear(who | news)
    await life.pass_time(60)
    assert plugin.heard == [True, False]

    # The same after a restart, and only once.
    await life.end()
    await life.begin()
    await life.settled()
    ruby, host = life.ruby, life.host
    await wakes()
    agent = ruby.session.creature.agent
    plugin, on = _memory(agent)
    assert on and plugin.get_options()["identity"] == own

    await host.change("ruby", {"settings": {"remembers": False}})
    await wakes()
    assert _memory(agent)[1] is False
    # What its user has switched on by hand is theirs.
    agent.plugins.enable(PLUGIN)
    await wakes()
    assert _memory(agent)[1] is True

    # The next Ruby knows nothing of this one.
    await host.remove("ruby")
    values = {"name": "Ruby", "creature": str(tmp_path / "jewel")}
    await life.pass_time(5)
    await host.create({**values, "settings": {"remembers": True}})
    await life.settled()
    plugin, on = _memory(life.ruby.session.creature.agent)
    assert on and plugin.get_options()["identity"] not in (own, "auto")
