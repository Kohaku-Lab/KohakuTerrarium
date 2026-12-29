"""``studio/gems/host/desk.py`` and ``letters.py``."""

from kohakuterrarium.builtins.plugins.gems.specs import TOOL_NAMES
from kohakuterrarium.studio.manage import letters
from kohakuterrarium.terrarium.tools.group import GROUP_TOOL_NAMES

from tests.helpers.managers.gem_life import DAY, HOUR, call


def _offered(creature):
    schemas = creature.agent.controller.live_tool_schemas()
    return {schema.name: schema.description for schema in schemas}


async def test_a_gem_is_offered_its_own_tools_and_no_group_tool(life, ruby):
    group = set(GROUP_TOOL_NAMES)
    ruby.session.creature.agent.controller.config.tool_format = "native"
    offered = _offered(ruby.session.creature)
    assert TOOL_NAMES <= offered.keys()
    assert offered.keys() & group == set()
    named = [name for name in group for said in offered.values() if name in said]
    assert named == [], "no description sends it to a tool that it does not have"
    helper = await life.creature("helper")
    helper.agent.controller.config.tool_format = "native"
    plain = _offered(helper)
    assert group <= plain.keys() and not plain.keys() & TOOL_NAMES
    assert "send_channel" in plain["ask"]


async def _work(ruby, **args):
    return await ruby.desk.call("kt_work", args)


async def test_the_list(life, ruby):
    assert (await _work(ruby)).text == "Your list is empty."
    done = await _work(ruby, what="fix the tests", wake="daily 08:30", note="flaky")
    said = "g1 is open. It wakes you daily 08:30."
    assert (done.text, done.did["do"]) == (said, "noted")
    shown = (await _work(ruby)).text
    assert shown == "- g1 [open] fix the tests | flaky | wakes you daily 08:30"
    await _work(ruby, item="g1", wake="none")
    assert "wakes you" not in (await _work(ruby)).text
    done = await _work(ruby, item="g1", state="done")
    assert done.did["do"] == "finished"
    assert (await _work(ruby)).text == "Your list is empty."

    # The next time it wakes, for no entry.
    now = life.clock.now()
    assert "You wake at" in (await _work(ruby, wake="in 1h", note="look")).text
    assert ruby.next().at == now + HOUR
    assert ruby.next().reason == "you chose this time: look"
    await _work(ruby, wake="none")
    assert now + HOUR < ruby.next().at <= now + DAY


async def test_mistakes_are_said(life, ruby):
    for args, words in (
        ({"what": "x", "state": "stopped_by_user"}, "'state' is one of"),
        ({"what": "x", "wake": "soon"}, "soon"),
        ({"what": "x", "session": "nothing"}, "No running session"),
        ({"what": "x", "session": "Ruby"}, "No running session"),
        ({"item": "g9", "note": "x"}, "g9"),
        ({"note": "x"}, "Name an 'item'"),
        ({"wake": "daily 09:00"}, "09:00 and 21:00"),
        ({"what": "x", "figure": "dance"}, "'figure' is one of"),
    ):
        done = await _work(ruby, **args)
        assert done.failed and words in done.text, args
    assert (await _work(ruby)).text == "Your list is empty."


async def test_its_figure_holds_what_it_chose_until_it_wakes(life, ruby):
    ruby.gem.look = "aquamarine"
    for said, shown in (("Rain", "rain"), ("none", ""), ("float (floats on", None)):
        done = await _work(ruby, figure=said)
        assert done.failed is (shown is None), said
        assert ruby.gem.state.figure == (shown or "")
    await _work(ruby, what="tidy up", figure="float (floats on the water)")
    assert ruby.gem.state.figure == "float"
    assert len(ruby.folder.work.open()) == 1
    ruby.wake_now()
    await life.settled()
    assert ruby.gem.state.figure == ""


async def test_an_entry_with_a_session_listens_to_it(life, ruby):
    creature = await life.creature("helper", "Mine")
    name = life.file_of(creature)
    done = await _work(ruby, what="watch Mine", session="Mine", state="waiting")
    assert not done.failed, done.text
    item = ruby.folder.work.get("g1")
    assert item.session == name
    assert ruby.gem.state.follows == {item.session_path: "always"}
    start = life.clock.now()
    await creature.agent.run("hello")
    await life.pass_time(60)
    assert len(life.wakes(start)) == 1
    assert f'{name} "Mine": Mine has finished its turn > "All done."' in (
        life.minds.read[-1]
    )
    assert f"session {name}: Mine ready" in life.minds.read[-1]


async def test_letters_reach_only_the_gems_of_that_engine(life, ruby):
    creature = await life.creature("helper", "Mine")
    assert letters.names(life.engine) == ["Ruby"]
    assert not letters.deliver(life.engine, creature, "Opal", "x")
    letters.unregister(life.engine, life.host)
    assert letters.names(life.engine) == []
    assert not letters.deliver(life.engine, creature, "Ruby", "x")
    letters.register(life.engine, life.host)
    start = life.clock.now()
    twin = await life.creature("helper", "Ruby")
    assert not letters.deliver(life.engine, twin, "Ruby", "for my own group")
    assert letters.deliver(life.engine, creature, "ruby", "help")
    await life.settled()
    (wake,) = life.wakes(start)
    assert wake["reasons"] == ["a creature wrote to you, see below"]
    assert (wake["said"], wake["nothing"]) == ("Nothing to do.", False)
    assert '"Mine": Mine writes to you > "help"' in life.minds.read[-1]


async def test_a_deed_keeps_its_time_and_the_place_it_was_done_at(life, ruby, tmp_path):
    helper = await life.creature("helper", "My work")
    where = life.file_of(helper)
    ruby.desk.did = []
    await ruby.desk.call("kt_change", {"action": "stop", "at": where})
    (deed,) = ruby.desk.did
    assert (deed["do"], deed["place"], deed["at"]) == ("stop", where, ruby.now())
    note = tmp_path / "report.txt"
    note.write_text("x", encoding="utf-8")
    await ruby.desk.call(
        "kt_send", {"to": "user", "text": "Done", "files": [str(note)]}
    )
    assert ruby.desk.did[-1]["files"] == [str(note)]


async def test_an_answer_to_a_letter_does_not_wake_it_again(life, ruby):
    friend = await life.creature("helper", "Friend")
    where = life.file_of(friend)
    start = life.clock.now()
    life.minds.gem = [call("kt_send", to=where, text="Look at the log."), "Answered."]
    letters.deliver(life.engine, friend, "Ruby", "help")
    await life.settled()
    await life.pass_time(HOUR)
    (wake,) = life.wakes(start)
    assert [deed["do"] for deed in wake["did"]] == ["wrote"]

    # Words of its own accord are another matter: it hears what comes of them.
    start = life.clock.now() + 1
    await life.pass_time(2)
    life.minds.gem = [call("kt_send", to=where, text="How far are you?"), "Asked."]
    await ruby.session.creature.agent.run("ask your friend how far it is")
    await life.settled()
    await life.pass_time(HOUR)
    assert len(life.wakes(start)) == 1
    assert "Friend has finished its turn" in life.minds.read[-1]
