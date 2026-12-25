"""Unit tests for :mod:`kohakuterrarium.session.pearls.record`."""

from types import SimpleNamespace

from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.session.pearls.record import new_version, publish_version
from tests.helpers.creatures.pearl_agents import PageOutput, RecordedAgent


async def test_a_version_reaches_the_client_and_the_session_log(store):
    agent = RecordedAgent(store)
    agent.at(3, 2, [(1, 1), (2, 1)])
    version = new_version(
        "w1", "page", "計畫", "apps/docs/x.html", media_type="text/html", data=[1]
    )
    await publish_version(agent, version)
    await agent.recorder.drain()
    (shown,) = agent.page.widget_events
    assert shown.type == "pearl_version" and shown.payload == version
    (row,) = [e for e in store.get_events("alice") if e["type"] == "pearl_version"]
    assert {key: row[key] for key in version} == version
    assert (row["turn_index"], row["branch_id"]) == (3, 2)


async def test_nothing_is_sent_without_a_session_or_outputs():
    page = PageOutput()
    agent = SimpleNamespace(output_router=OutputRouter(page), session_store=None)
    version = new_version("p", "image", "a", "x", media_type="image/png")
    await publish_version(agent, version)
    assert page.widget_events == []
    await publish_version(object(), version)
