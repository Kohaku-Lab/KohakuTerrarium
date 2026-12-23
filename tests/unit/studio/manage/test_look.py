"""``studio/manage/look.py``."""

import asyncio

from kohakuterrarium.studio.identity.ui_prefs import save_prefs
from kohakuterrarium.terrarium.service.direct import question_of
from tests.helpers.waiting import wait_until


async def test_running_sessions_and_their_exchanges(desk):
    assert (await desk("kt_look")).text == "No session is running."
    creature = await desk.life.creature("helper", "My work")
    own = await desk.life.creature("jewel", "Ruby")
    desk.home = own.graph_id
    await creature.agent.run("hello")
    listed = (await desk("kt_look")).text
    assert listed.startswith(f'{desk.life.file_of(creature)} "My work" in ')
    assert "My work completed" in listed and "Ruby" not in listed
    one = (await desk("kt_look", at="My work")).text
    assert "> hello\nAll done." in one
    assert (await desk("kt_look", at=f"{creature.graph_id}/ghost")).failed


async def test_a_saved_session_is_read_without_running_it(desk):
    creature = await desk.life.creature("helper", "Old work")
    await creature.agent.run("hello")
    session_id = desk.life.file_of(creature)
    await desk("kt_change", action="stop", at=session_id)
    text = (await desk("kt_look", at=session_id)).text
    assert "(saved, not running)" in text and "> hello\nAll done." in text
    assert desk.life.engine._session_stores == {}
    assert session_id in (await desk("kt_look", at="recent")).text
    assert session_id in (await desk("kt_look", search="hello")).text
    assert (await desk("kt_look", search="zebra")).text == "No saved session fits."


async def test_a_waiting_question_with_its_choices_can_be_found(desk):
    creature = await desk.life.creature("helper", "Asker")
    await desk.life.service.toggle_plugin(creature.creature_id, "permgate", False)
    turn = asyncio.create_task(creature.agent.run("[direct from me] ask first"))
    await wait_until(lambda: question_of(creature))
    text = (await desk("kt_look", at="waiting")).text
    assert text.endswith("Blue or red?") and "helper" not in text.split(" from ")[0]
    question = text.split(" from ")[0]
    assert question in (await desk("kt_look")).text
    assert (await desk("kt_send", to=question, text="blue")).did["do"] == "answered"
    await asyncio.wait_for(turn, 10)
    assert (await desk("kt_look", at="waiting")).text == "Nobody waits for an answer."
    assert (await desk("kt_send", to=question, text="red")).failed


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
