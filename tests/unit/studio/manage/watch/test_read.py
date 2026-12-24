"""``studio/manage/watch/read.py``: what is new in a session."""

import pytest

from kohakuterrarium.modules.output.router import turn
from kohakuterrarium.studio.manage.views import running_here
from kohakuterrarium.studio.manage.watch.read import Baseline, read_session


@pytest.fixture
def still(monkeypatch):
    """Everything happens within one step of the computer's clock."""
    monkeypatch.setattr(turn, "utc_now", lambda: "2027-01-04T00:00:00+00:00")


async def test_two_turns_that_end_at_the_same_time_are_two(desk, still):
    creature = await desk.life.creature("helper", "Mine")
    await creature.agent.run("hello")
    told = Baseline()

    def view():
        return running_here(desk.life.engine)[creature.graph_id]

    def news():
        return [entry["kind"] for entry in read_session(view(), told, 100)]

    told.take(view().members)

    assert news() == [], "what was before is no news"
    for _ in range(2):
        await creature.agent.run("hello")
        assert news() == ["ended"]
        assert news() == []
