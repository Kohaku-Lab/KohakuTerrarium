"""Unit tests for :mod:`kohakuterrarium.terrarium.creature.pearls`."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.tools.app.show import ShowAppTool
from kohakuterrarium.errors import ConflictError, NotFoundError
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.session.pearls.record import new_version, publish_version
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.creature.pearls import (
    creature_pearls,
    pearl_content,
    pearl_version,
    restore_pearl,
)
from tests.helpers.pearl_agents import RecordedAgent

FIRST = "<h1>一</h1>"


@pytest.fixture
def store(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    yield store
    store.close()


@pytest.fixture
def creature(store):
    return SimpleNamespace(name="shown name", agent=RecordedAgent(store))


async def _app(creature, tmp_path):
    """An app with two versions; returns the tool, its context and the app id."""
    agent = creature.agent
    tool = ShowAppTool()
    ctx = ToolContext(agent_name="a", session=None, working_dir=tmp_path, agent=agent)
    opened = await tool._execute(
        {"title": "Plan", "html": FIRST, "data": {"n": 1}}, ctx
    )
    wid = opened.output.split()[1]
    await tool._execute({"update": wid, "html": "<h1>two</h1>", "data": {"n": 2}}, ctx)
    await agent.recorder.drain()
    return tool, ctx, wid


async def _versions(creature, store):
    await creature.agent.recorder.drain()
    (pearl,) = (await creature_pearls(creature, store))["pearls"]
    return pearl["versions"]


async def test_without_a_session_nothing_is_recorded(creature):
    listed = await creature_pearls(creature, None)
    assert listed == {"recorded": False, "pearls": []}


async def test_a_page_restores_as_the_newest_version_and_the_running_app(
    creature, store, tmp_path
):
    tool, ctx, wid = await _app(creature, tmp_path)
    first, second = await _versions(creature, store)
    detail = await pearl_version(creature, store, wid, first["version_id"])
    assert detail["html"] == FIRST and detail["data"] == {"n": 1}
    assert detail["allowed_hosts"] == list(tool.allowed_hosts)

    listed = await restore_pearl(creature, store, wid, first["version_id"])
    restored = listed["pearls"][0]["versions"][-1]
    assert restored["number"] == 3 and restored["made_by"] == "user"
    assert restored["change"] == {"kind": "restored", "number": 1}
    updates = [e for e in creature.agent.page.widget_events if e.type == "widget"]
    assert updates[-1].payload["spec"]["data"] == {"n": 1}

    # The creature is told to look again before it can edit what the user restored.
    patch = {"update": wid, "patch": [{"find": "一", "replace": "三"}]}
    assert "read the app first" in (await tool._execute(patch, ctx)).error
    assert FIRST in (await tool._execute({"read": wid}, ctx)).output
    assert (await tool._execute(patch, ctx)).error is None
    versions = await _versions(creature, store)
    assert [v["change"]["kind"] for v in versions] == [
        "made",
        "replaced",
        "restored",
        "edited",
    ]
    assert second["version_id"] == versions[1]["version_id"]


async def test_the_latest_version_and_an_unknown_one_are_refused(
    creature, store, tmp_path
):
    _, _, wid = await _app(creature, tmp_path)
    latest = (await _versions(creature, store))[-1]
    with pytest.raises(ConflictError):
        await restore_pearl(creature, store, wid, latest["version_id"])
    for operation in (restore_pearl, pearl_version, pearl_content):
        with pytest.raises(NotFoundError):
            await operation(creature, store, wid, "v_unknown")
    assert len(await _versions(creature, store)) == 2


async def test_an_image_restores_with_its_bytes(creature, store):
    for body in (b"one", b"two"):
        rel = f"canvas_images/{body.decode()}/a.png"
        store.write_artifact(rel, body)
        await publish_version(
            creature.agent,
            new_version("i_1", "image", "a.png", rel, media_type="image/png"),
        )
    first, _ = await _versions(creature, store)
    listed = await restore_pearl(creature, store, "i_1", first["version_id"])
    newest = listed["pearls"][0]["versions"][-1]
    content = await pearl_content(creature, store, "i_1", newest["version_id"])
    assert content == {"content": b"one", "media_type": "image/png"}
    assert newest["number"] == 3
