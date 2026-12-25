"""What ``/goal`` does to the goals of a running terrarium, and for whom."""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.terrarium.drive.goal import build_goal_spec
from kohakuterrarium.terrarium.drive.models import ActorRef, DriveStatus
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM

ALICE = ActorRef("user", "alice")


@pytest.fixture
async def room(tmp_path):
    """Two creatures of one graph and the ``/goal`` of the first."""
    async with Terrarium(pwd=str(tmp_path)) as engine:
        added = []
        for name in ("worker", "other"):
            config = AgentConfig(
                name=name,
                system_prompt="work",
                agent_path=tmp_path,
                input=InputConfig(type="none"),
                output=OutputConfig(type="none"),
            )
            graph = added[0].graph_id if added else None
            script = ScriptedLLM(["ok"] * 60)
            added.append(
                await engine.add_creature(
                    config, creature_id=name, graph=graph, llm=script
                )
            )
        worker = added[0]
        service = LocalTerrariumService(engine)
        command = worker.agent.list_user_commands()["goal"]

        async def goal(line, **extra):
            given = {"service": service, "creature_id": "worker", "is_operator": True}
            given |= {"principal": "user:alice", **extra}
            context = UserCommandContext(agent=worker.agent, extra=given)
            return await command.execute(line, context)

        async def make(title, kind="goal", owner=ALICE):
            request = CreateDriveRequest(
                kind=kind,
                title=title,
                scope_type="graph",
                scope_id=worker.graph_id,
                owner=owner,
                owner_scope="actor",
                created_by=owner,
                spec=build_goal_spec(title) if kind == "goal" else {},
                assignee_creature_id="worker",
            )
            view = await service.create_drive(
                request, graph_id=worker.graph_id, actor=ALICE, operator=True
            )
            return view.record.drive_id

        async def look(drive_id):
            return await service.get_drive(drive_id, actor=ALICE, is_privileged=True)

        async def put(drive_id, status):
            record = (await look(drive_id)).record
            await service.transition_drive(
                drive_id,
                status,
                expected_revision=record.revision,
                actor=ALICE,
                is_privileged=True,
            )

        yield SimpleNamespace(
            goal=goal, make=make, look=look, put=put, service=service, worker=worker
        )


def _id(result):
    return result.data["fields"][0]["value"]


async def test_a_user_leads_their_goals(room):
    assert (
        await room.goal("list")
    ).output == "No live drives with a goal in this graph."
    first = await room.goal("set autonomy=manual Fix the auth race")
    assert "autonomy=manual" in first.output
    old = _id(first)
    record = (await room.look(old)).record
    assert (record.owner, record.spec["autonomy"]) == (ALICE, "manual")
    assert await room.service.list_drive_deliveries(old), "it begins at once"

    # It goes on by itself unless the user says manual.
    second = await room.goal("set policy=user_confirm criteria=a;b Port it")
    new = _id(second)
    assert f"1 other live drive stays assigned here: {old} [active]" in second.output
    assert "autonomy=manual" not in second.output
    spec = (await room.look(new)).record.spec
    assert spec["autonomy"] == "continue_when_ready"
    assert spec["objective"] == "Port it" and spec["success_criteria"] == ["a", "b"]

    # Without an id: the newest goal the action is possible for.
    for line, chosen, status in [
        ("pause", new, "paused"),
        ("pause", old, "paused"),
        ("resume", new, "active"),
        ("complete", new, "completed"),
        ("", old, "paused"),
        ("complete", old, "completed"),
    ]:
        result = await room.goal(line)
        assert result.success, (line, result.error)
        assert f"{chosen} [status: {status}]" in result.output
        assert (await room.look(chosen)).record.status.value == status
    assert "no drive eligible to complete" in (await room.goal("complete")).error

    # What is over is gone from the list and still shown when named.
    assert (
        await room.goal("list")
    ).output == "No live drives with a goal in this graph."
    assert "[status: completed]" in (await room.goal(f"show {old}")).output


async def test_a_goal_goes_on_after_it_was_active_or_cancelled(room):
    goal_id = await room.make("Fix it")

    async def turns(number):
        while True:
            given = await room.service.list_drive_deliveries(goal_id)
            if [one.state for one in given].count("acknowledged") >= number:
                return
            await asyncio.sleep(0.005)

    await asyncio.wait_for(turns(1), 10)
    assert (await room.goal("resume")).output.startswith(f"Drive resumed: {goal_id}")
    await asyncio.wait_for(turns(2), 10)
    assert (await room.look(goal_id)).record.status is DriveStatus.ACTIVE
    assert (await room.goal("cancel")).output.startswith(f"Drive cancelled: {goal_id}")
    assert (await room.goal("resume")).error, "only by its id"
    assert (await room.goal(f"resume {goal_id}")).success
    assert (await room.look(goal_id)).record.status is DriveStatus.ACTIVE


async def _refuses(room, goal_id, status, actions):
    for action in actions:
        error = (await room.goal(f"{action} {goal_id}")).error
        assert f"cannot {action}" in error and f"status is {status.value}" in error
    assert (await room.look(goal_id)).record.status is status


async def test_an_action_a_goal_is_not_in_the_state_for(room):
    goal_id = await room.make("Fix it")
    for status, actions in [
        (DriveStatus.WAITING, ["complete"]),
        (DriveStatus.BLOCKED, ["complete"]),
        (DriveStatus.PAUSED, ["pause"]),
        (DriveStatus.CANCELLED, ["cancel", "pause", "complete"]),
    ]:
        await room.put(goal_id, status)
        await _refuses(room, goal_id, status, actions)
    done = await room.make("Done already")
    assert (await room.goal(f"complete {done}")).success
    actions = ["resume", "complete", "pause", "cancel"]
    await _refuses(room, done, DriveStatus.COMPLETED, actions)


async def test_the_goal_of_a_creature_is_led_by_an_operator_only(room):
    goal_id = await room.make("Own idea", owner=ActorRef("creature", "worker"))
    for action in ("pause", "complete", "cancel"):
        refused = await room.goal(f"{action} {goal_id}", is_operator=False)
        assert refused.error
        assert (await room.look(goal_id)).record.status is DriveStatus.ACTIVE
    assert (await room.goal(f"pause {goal_id}")).success
    assert (await room.goal(f"complete {goal_id}")).success
    # Who does not say that they are an operator is none.
    own = await room.make("Mine")
    assert (await room.goal(f"pause {own}", is_operator=None)).success
    for line in ("set Another", f"assign {own} other"):
        assert "permission denied" in (await room.goal(line, is_operator=None)).error
    assert (await room.goal(f"assign {own} other")).success
    assert (await room.look(own)).assignee_creature_id == "other"


async def test_only_goals_are_reached(room):
    drive_id = await room.make("Something else", kind="generic")
    for verb in ("show", "pause", "resume", "cancel", "complete"):
        assert "has no goal" in (await room.goal(f"{verb} {drive_id}")).error, verb
    assert "has no goal" in (await room.goal(f"assign {drive_id} other")).error
    view = await room.look(drive_id)
    assert view.record.status is DriveStatus.ACTIVE
    assert view.assignee_creature_id == "worker"


async def test_the_limit_of_live_goals_says_what_to_do(room):
    for number in range(40):
        result = await room.goal(f"set Goal {number}")
        if result.error:
            break
    assert "at the drive limit" in result.error and "/goal pause|cancel" in result.error


@pytest.mark.parametrize(
    ("line", "extra", "said"),
    [
        ("show", {"service": None}, "terrarium"),
        ("show", {"creature_id": ""}, "creature"),
        ("show", {"principal": "creature:worker"}, "only the user"),
        ("frobnicate", {}, "Usage:"),
        ("set", {}, "Usage:"),
        ("set policy=vibes Fix it", {}, "invalid goal"),
        ("assign x", {}, "Usage:"),
    ],
)
async def test_what_cannot_be_done_is_said(room, line, extra, said):
    assert said in (await room.goal(line, **extra)).error
