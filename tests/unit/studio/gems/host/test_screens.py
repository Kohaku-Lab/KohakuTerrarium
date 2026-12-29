"""``studio/gems/host/screens.py``: the browser and the computer of one Gem."""

from kohakuterrarium.browser.program.here import PROGRAM
from kohakuterrarium.computer.places.known import known_places
from kohakuterrarium.core.tools.gate import visible_tool_names

BROWSER, COMPUTER = "browser_act", "computer_do"


def _has(creature) -> set[str]:
    """Which of the two its model is given a tool for."""
    agent = creature.agent
    names = visible_tool_names(agent.registry, agent._visible_catalog())
    return {BROWSER, COMPUTER} & set(names)


async def test_a_gem_has_what_its_user_set_for_it_and_nobody_else_does(
    life, ruby, monkeypatch
):
    there = [""]
    monkeypatch.setattr(PROGRAM, "can_be_here", lambda: True)
    monkeypatch.setattr(PROGRAM, "uses", lambda: there[0])
    own, place = ruby.session.creature, next(iter(known_places()))
    helper = await life.creature("helper")
    assert not _has(own) and "a browser of your own" not in ruby.desk.prompt()

    # As soon as this computer has one, without the switch for every creature.
    there[0] = "chromium"
    assert _has(own) == {BROWSER} and "a browser of your own" in ruby.desk.prompt()
    assert not _has(helper)

    await life.host.change("ruby", {"settings": {"computer": place}})
    assert _has(own) == {BROWSER, COMPUTER}
    assert "a browser and a computer of your own" in ruby.desk.prompt()
    await life.host.change("ruby", {"settings": {"browser": False}})
    assert _has(own) == {COMPUTER}
    assert own.agent.plugins.get_plugin("browser").standing() == "off"

    await life.end()
    await life.begin()
    own = await life.ruby.session.ready()
    assert _has(own) == {COMPUTER}
