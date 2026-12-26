"""``studio/manage/look.py``."""

import asyncio
import re
from datetime import datetime, timedelta

from kohakuterrarium.session.pearls.record import new_version
from kohakuterrarium.studio.identity.ui_prefs import save_prefs
from kohakuterrarium.studio.manage.caller import Caller
from kohakuterrarium.terrarium.service.direct import question_of
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from tests.helpers.waiting import wait_until


class _Refuses(ScriptedLLM):
    """A model whose service takes no request."""

    async def chat(self, messages, **options):
        raise ValueError("No credit")
        yield


# The start of a day as KT writes it, also when midnight passes during a test.
_TODAY = r"\d{4}-\d\d-\d\d"


async def test_running_sessions_and_their_exchanges(desk):
    assert (await desk("kt_look")).text == "No session is running."
    creature = await desk.life.creature("helper", "My work")
    own = await desk.life.creature("jewel", "Ruby")
    desk.home = own.graph_id
    await creature.agent.run("hello")
    listed = (await desk("kt_look")).text
    assert listed.startswith(f'{desk.life.file_of(creature)} "My work" in ')
    assert "My work ready" in listed and "Ruby" not in listed
    one = (await desk("kt_look", at="My work")).text
    assert re.search(rf"> \[{_TODAY} \d\d:\d\d\] hello\nAll done\.", one)
    assert (await desk("kt_look", at=f"{creature.graph_id}/ghost")).failed


async def test_a_saved_session_is_read_without_running_it(desk):
    creature = await desk.life.creature("helper", "Old work")
    await creature.agent.run("hello")
    session_id = desk.life.file_of(creature)
    page = new_version(
        "map", "page", "A map", "pearls/map.html", media_type="text/html"
    )
    name = creature.agent.config.name
    creature.agent.session_store.append_event(name, "pearl_version", page)
    made = 'Made 1 in all, listed on [Pearls](/?open=pearls): "A map" (page)'
    assert made in (await desk("kt_look", at=session_id)).text
    await desk("kt_change", action="stop", at=session_id)
    text = (await desk("kt_look", at=session_id)).text
    assert re.search(rf"\(saved, not running since {_TODAY} \d\d:\d\d\)", text)
    assert re.search(rf"> \[{_TODAY} \d\d:\d\d\] hello\nAll done\.", text)
    assert made in text
    assert desk.life.engine._session_stores == {}
    assert session_id in (await desk("kt_look", at="recent")).text
    assert session_id in (await desk("kt_look", search="hello")).text
    assert (await desk("kt_look", search="zebra")).text == "No saved session fits."
    # What a Gems is told when it wakes: only what something happened in since.
    caller, now = Caller("gem", "ruby", "Ruby"), datetime.now().timestamp()
    for since, listed in ((now - 3600, True), (now + 3600, False)):
        runs, new = await desk.manage.glance(caller, since, {})
        assert runs == "No session is running."
        assert session_id in new if listed else new == "- none"


async def test_saved_sessions_are_listed_without_its_own_and_in_local_time(desk):
    creature = await desk.life.creature("helper", "Old work")
    own = await desk.life.creature("jewel", "Ruby")
    desk.home = own.graph_id
    before = datetime.now()
    for one in (creature, own):
        await one.agent.run("hello")
    listed = (await desk("kt_look", at="recent")).text
    assert desk.life.file_of(creature) in listed
    assert desk.life.file_of(own) not in listed and "more;" not in listed
    when = datetime.fromisoformat(re.search(r"\d{4}-\d\d-\d\d \d\d:\d\d", listed)[0])
    assert abs(when - before) < timedelta(minutes=10)


async def test_a_waiting_question_with_its_choices_can_be_found(desk):
    creature = await desk.life.creature("helper", "Asker")
    await desk.life.service.toggle_plugin(creature.creature_id, "permgate", False)
    turn = asyncio.create_task(creature.agent.run("[direct from me] ask first"))
    await wait_until(lambda: question_of(creature))
    text = (await desk("kt_look", at="waiting")).text
    assert (
        "Blue or red? (stands still" in text and "helper" not in text.split(" from ")[0]
    )
    question = text.split(" from ")[0]
    assert question in (await desk("kt_look")).text
    assert (await desk("kt_send", to=question, text="blue")).did["do"] == "answered"
    await asyncio.wait_for(turn, 10)
    assert (await desk("kt_look", at="waiting")).text == "Nobody waits for an answer."
    assert (await desk("kt_send", to=question, text="red")).failed


async def test_a_creature_whose_model_does_not_answer_says_so(desk):
    creature = await desk.life.creature("helper", "Long work")
    creature.agent.llm = ScriptedLLM([ScriptEntry("", breaks=True), "Done."])
    creature.agent.controller.llm = creature.agent.llm
    turn = asyncio.create_task(creature.agent.run("hello"))
    await wait_until(creature.agent.outage.told)
    assert "does not answer, asks it again at" in (await desk("kt_look")).text
    creature.agent.outage.try_now()
    await asyncio.wait_for(turn, 10)
    assert "Long work ready" in (await desk("kt_look")).text


async def test_a_creature_that_stopped_says_why(desk):
    creature = await desk.life.creature("helper", "Long work")
    creature.agent.llm = creature.agent.controller.llm = _Refuses()
    await creature.agent.run("hello", raise_on_error=False)
    assert "failed: No credit" in (await desk("kt_look")).text
    creature.agent.llm = creature.agent.controller.llm = ScriptedLLM(["Done."])
    await creature.agent.run("again")
    assert "No credit" not in (await desk("kt_look")).text


async def test_the_other_words(desk):
    assert "computer" in (await desk("kt_look", at="machines")).text
    assert not (await desk("kt_look", at="catalog")).failed
    assert not (await desk("kt_look", at="projects")).failed
    unknown = await desk("kt_look", at="nothing like that")
    assert unknown.failed and "kt_look without arguments" in unknown.text


async def test_a_project_is_there_with_its_first_session(desk, tmp_path):
    assert "newcomer" not in (await desk("kt_look", at="projects")).text
    (tmp_path / "newcomer").mkdir()
    folder = str(tmp_path / "newcomer")
    await desk("kt_start", task="count", title="Count", project=folder)
    found = (await desk("kt_look", at="projects")).text
    assert f"newcomer: {folder}, 1 sessions" in found


async def test_a_user_who_asks_about_kt_gets_the_page_and_the_value(desk):
    save_prefs({"kt-locale": "en"})
    creature = await desk.life.creature("helper", "Old work")
    await creature.agent.run("hello")
    found = (await desk("kt_look", at="guide", search="where are my old sessions")).text
    assert "guide/NAME" in found and "Now: 1 there, in " in found
    page = (await desk("kt_look", at="guide/sessions")).text
    assert page.startswith("# Sessions") and "(/?open=history)" in page
    assert "sessions: " in (await desk("kt_look", at="settings", search="old")).text
    ghost = await desk("kt_look", at="guide/ghost")
    assert ghost.failed and "No page is called 'ghost'" in ghost.text
    assert (await desk("kt_look", at="settings/ghost")).failed


async def test_a_channel_is_read_and_one_of_its_messages_answered(desk):
    ada = await desk.life.creature("helper", "Ada")
    bob = await desk.life.creature("helper", "Bob")
    await desk.life.engine.connect(ada.creature_id, bob.creature_id, channel="plans")
    session = desk.life.file_of(ada)
    place = f"{session}/#plans"
    assert "#plans" in (await desk("kt_look", at=session)).text
    assert (await desk("kt_look", at=place)).text == "Nothing was said in #plans yet."
    for word in ("who takes part 1?", "who takes part 2?"):
        await desk("kt_send", to=place, text=word)
    first, second = (await desk("kt_look", at=place)).text.splitlines()
    found = re.fullmatch(r"\[.{16}\] Ruby #(\w{6}): who takes part 1\?", first)
    assert found and second.endswith("part 2?")
    assert (await desk("kt_look", at=place, last=1)).text == second

    sent = await desk("kt_send", to=place, text="I do", reply_to=f"#{found[1]}")
    assert sent.text == f"Sent to #plans in {session}."
    last = (await desk("kt_look", at=place, last=1)).text
    assert last.endswith('(answers Ruby: "who takes part 1?"): I do')
    lost = await desk("kt_send", to=place, text="hm", reply_to="ffffff")
    assert "there is no message #ffffff" in lost.text and not lost.failed
    wrong = await desk("kt_send", to=session, text="x", reply_to=found[1])
    assert wrong.failed and "message of a channel" in wrong.text
    ghost = await desk("kt_look", at=f"{session}/#ghost")
    assert ghost.failed and "there are: #plans" in ghost.text

    # The same of a session that is only saved.
    await desk("kt_change", action="stop", at=session)
    saved = (await desk("kt_look", at=place)).text.splitlines()
    assert saved[:2] == [first, second] and saved[2] == last
    ghost = await desk("kt_look", at=f"{session}/#ghost")
    assert ghost.failed and "there are: #plans" in ghost.text
    assert (await desk("kt_look", at="nowhere/#plans")).failed
