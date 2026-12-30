"""``studio/manage/start.py`` and ``unattended.py``."""

from kohakuterrarium.studio.manage.catalog import find_folder
from kohakuterrarium.studio.manage.unattended import ungate


def _only(desk):
    (session_id,) = desk.life.engine._session_stores
    return session_id, desk.life.members(session_id)[0]


async def test_the_same_call_starts_one_session(desk):
    for _ in range(2):
        done = await desk("kt_start", task="x", title="X", call_id="c1")
    assert "already started" in done.text and done.did is None
    await desk("kt_start", task="x", title="X", call_id="c2")
    assert len(desk.life.engine._session_stores) == 2


async def test_nothing_waits_for_approval_until_the_user_wants_it(desk):
    await desk("kt_start", task="x", title="X")
    session_id, creature = _only(desk)
    assert list(desk.book.follows.values()) == [True], "each of its turns is told"
    plugins = creature.agent.plugins
    assert not plugins.is_enabled("permgate")
    await desk.life.service.toggle_plugin(creature.creature_id, "permgate", True)
    await ungate(desk.life.service, session_id)
    assert plugins.is_enabled("permgate"), "the user's own choice stays"

    mine = await desk.life.creature("helper")
    await ungate(desk.life.service, mine.graph_id)
    assert mine.agent.plugins.is_enabled("permgate")


async def test_a_saved_session_is_continued(desk):
    creature = await desk.life.creature("helper", "Old work")
    await creature.agent.run("hello")
    session_id = desk.life.file_of(creature)
    path = desk.life.engine._session_stores[creature.graph_id].kept_path
    await desk("kt_change", action="stop", at=session_id)
    assert desk.life.engine._session_stores == {}
    done = await desk("kt_start", task="go on", **{"with": session_id})
    assert (done.did["do"], done.did["title"]) == ("continued", "Old work"), done.text
    assert desk.book.follows == {path: False}


async def test_mistakes_are_said_and_start_nothing(desk, tmp_path):
    wrong = [
        ({"task": "x"}, "'title'"),
        ({"with": "nobody"}, "no creature or team 'nobody'"),
        ({"project": "nowhere"}, "no project or folder 'nowhere'"),
        ({"folder": "/work/site"}, "no 'folder'"),
        ({"machine": "moon"}, "no machine 'moon'"),
    ]
    for args, words in wrong:
        args = args if args == {"task": "x"} else {"task": "x", "title": "x", **args}
        done = await desk("kt_start", **args)
        assert done.failed and words in done.text
    desk.refused = {str(tmp_path), str(tmp_path / "jewel")}
    for args in ({"project": str(tmp_path)}, {"with": str(tmp_path / "jewel")}):
        assert (await desk("kt_start", task="x", title="x", **args)).failed
    assert desk.life.engine._session_stores == {}


async def test_a_project_that_only_runs_elsewhere_finds_its_machine(desk, tmp_path):
    here, there = tmp_path / "proj", "/home/ada/proj"
    here.mkdir()
    await desk("kt_start", task="x", title="X", project=str(here))
    known = {"reach": desk.manage.reach, "live": [("w1", there)]}
    assert find_folder("proj", **known) == (str(here), "_host")
    assert find_folder("proj", machine="w1", **known) == (there, "w1")
    assert find_folder(there, **known) == (there, "w1")
