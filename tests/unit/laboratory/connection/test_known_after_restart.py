"""What a host that starts again expects of the machines the one before knew."""

import asyncio
import json
import time
from types import SimpleNamespace

import pytest

from kohakuterrarium.api import deps, node
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.boot_restore import restore_on_boot
from kohakuterrarium.api.routes.persistence.resume import resume  # noqa: F401
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.delivery import held
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.session import run_state
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.cluster import known_machines
from kohakuterrarium.terrarium.tools.send import GroupSendTool, SendChannelTool
from kohakuterrarium.terrarium.tools.status import GroupStatusTool
from kohakuterrarium.utils.file.atomic import read_json
from tests.helpers.host_and_worker import another_worker, host_and_worker
from tests.helpers.two_workers import read_by
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


async def _session(one, name):
    """A creature of the worker in a session of its own, saved here too."""
    session = await lifecycle.start_creature(
        one.service, config=AgentConfig(name=name), on_node="w1"
    )
    copy = one.service.mirror.path_of(session.session_id)
    await wait_until(lambda: copy.exists(), timeout=10)
    return session.session_id


def _away(one):
    return {m["node_id"]: m for m in one.service._record.absent_workers()}


def _listed(one):
    return {row.session_id for row in lifecycle.list_sessions(one.service)}


async def test_a_session_is_there_again_with_its_machine(tmp_path, monkeypatch):
    """The machine was here when the host stopped, and does not come at once."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        session_id = await _session(one, "far")
        began = time.time()
        one.wire.go_dead()
        await one.restart_host()
        # It does not wait long for the goodbye of a silent machine.
        assert time.time() - began < 6
        one.wire.cut()
        (machine,) = _away(one).values()
        assert machine["sessions"] == [session_id]
        assert began <= machine["last_seen"] <= time.time()
        assert _listed(one) == set()
        with pytest.raises(KeyError, match="'w1' is not connected"):
            lifecycle.get_session(one.service, session_id)

        # The next host has it from this one.
        await one.restart_host()
        assert _away(one) == {"w1": machine}
        await one.come_back()
        await wait_until(lambda: _listed(one) == {session_id}, timeout=10)
        assert _away(one) == {}


async def test_a_team_taken_apart_stays_so_for_a_host_killed_right_after(
    tmp_path, monkeypatch
):
    async with (
        host_and_worker(tmp_path, monkeypatch) as one,
        another_worker(one, "w2", tmp_path / "w2"),
    ):
        ends = []
        for node in ("w1", "w2"):
            session = await lifecycle.start_creature(
                one.service, config=AgentConfig(name=f"on {node}"), on_node=node
            )
            ends.append(session.creatures[0]["creature_id"])

        def linked():
            rows = read_json(one.sessions / ".kt-machines.json") or []
            return {row["node"] for row in rows if row["links"]}

        # Nothing else runs between the answer and the look at the file.
        await one.service.connect(*ends, channel="talk")
        assert linked() == {"w1", "w2"}
        await one.service.disconnect(*ends, channel="talk")
        assert linked() == set()


async def test_a_session_that_comes_back_is_only_in_the_team_it_says(
    tmp_path, monkeypatch
):
    """The host was ended before it noted that the two are no team any more."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        known = one.sessions / known_machines.FILE_NAME
        async with another_worker(one, "w2", tmp_path / "w2"):
            made = [
                await lifecycle.start_creature(
                    one.service, config=AgentConfig(name=name), on_node=node
                )
                for name, node in (("tom", "w1"), ("lea", "w2"))
            ]
            tom, lea = (session.session_id for session in made)
            ends = [session.creatures[0]["creature_id"] for session in made]
            await one.service.connect(*ends, channel="plan")
            before = known.read_text(encoding="utf-8")
            await one.service.disconnect(*ends, channel="plan")
            copy = one.service.mirror.path_of(lea)
            await wait_until(lambda: copy.exists(), timeout=10)
        await one.leave()
        expect = known_machines.KnownMachines.expect

        def expect_as_before(self):
            known.write_text(before, encoding="utf-8")
            expect(self)

        monkeypatch.setattr(known_machines.KnownMachines, "expect", expect_as_before)
        await one.restart_host()
        await one.come_back()
        async with another_worker(one, "w2", tmp_path / "w2"):
            await wait_until(lambda: _listed(one) == {tom, lea}, timeout=20)
            team_of = one.service._record.team_of
            await wait_until(lambda: team_of(one.service, tom) == {tom}, timeout=10)


async def test_who_comes_back_a_moment_before_the_team_is_brought_to_it(
    tmp_path, monkeypatch
):
    """The other machine is there while the sessions of this one are being resumed."""
    async with host_and_worker(tmp_path, monkeypatch) as one:

        async def run(*names):
            async with asyncio.timeout(20):
                while {c.name for c in await one.service.list_creatures()} != {*names}:
                    await asyncio.sleep(0.05)

        async with another_worker(one, "w2", tmp_path / "w2"):
            ends = []
            for name, where in (("tom", "w1"), ("lea", "w2")):
                session = await lifecycle.start_creature(
                    one.service, config=AgentConfig(name=name), on_node=where
                )
                ends.append(session.creatures[0]["creature_id"])
                copy = one.service.mirror.path_of(session.session_id)
                await wait_until(lambda: copy.exists(), timeout=10)
            await one.service.connect(*ends, channel="plan")
        await one.leave()
        await one.restart_host()
        brings = node.bring_members_back

        async def bring(service, node_id):
            await brings(service, node_id)
            if node_id == "w2":
                await one.come_back()
                await run("tom")

        monkeypatch.setattr(node, "bring_members_back", bring)
        async with another_worker(one, "w2", tmp_path / "w2"):
            await run("tom", "lea")


@pytest.fixture
def no_service_left():
    yield
    deps.set_service(None)


@pytest.mark.usefixtures("no_service_left")
@pytest.mark.parametrize("hearer", ["lead", "far"])
async def test_its_team_can_see_it_and_write_to_it(tmp_path, monkeypatch, hearer):
    """The creature on this computer uses its tools before the machine is back."""
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    monkeypatch.setattr(held, "RETRY_SECONDS", 60)
    app = SimpleNamespace(state=SimpleNamespace(scopes=None, auth_config=AuthConfig()))
    async with host_and_worker(tmp_path, monkeypatch) as one:
        await _session(one, "far")
        (far,) = one.engine.list_creatures()
        config = AgentConfig(name="lead")
        lead = (await lifecycle.start_creature(one.service, config=config)).creatures[0]
        ends = [lead["creature_id"], far.creature_id]
        sender, listener = ends if hearer == "far" else reversed(ends)
        await one.service.connect(sender, listener, channel="talk")
        await one.service.list_creatures()
        await one.service.saved_teams.settled()

        await one.leave()
        await one.restart_host()
        monkeypatch.setattr(run_state, "BOOT_ID", "the next boot")
        deps.set_service(one.service)
        (came,) = await restore_on_boot(app)
        assert came["status"] == "restored", came

        async def use(tool, **args):
            engine = one.node.engine
            (caller,) = engine.list_creatures()
            context = ToolContext(
                agent_name="lead",
                session=None,
                working_dir=tmp_path,
                environment=engine._environments[caller.graph_id],
                creature_id=caller.creature_id,
            )
            return await tool()._execute(args, context=context)

        status = (await use(GroupStatusTool)).get_text_output()
        assert f"far [{far.creature_id}]: away" in status and "INCOMPLETE" not in status
        assert (await use(GroupSendTool, to="nobody", message="hi")).error
        sent = await use(GroupSendTool, to="far", message="a word to you")
        assert json.loads(sent.get_text_output())["held_for"] == "w1"

        await one.come_back()
        await wait_until(lambda: "a word to you" in read_by(far), timeout=10)
        assert read_by(far).count("a word to you") == 1


async def test_a_worker_sends_what_waited_once_another_is_back(tmp_path, monkeypatch):
    monkeypatch.setattr(held, "RETRY_SECONDS", 60)
    async with (
        host_and_worker(tmp_path, monkeypatch) as one,
        another_worker(one, "w2", tmp_path / "w2") as engine,
    ):
        await _session(one, "far")
        config = AgentConfig(name="near")
        await lifecycle.start_creature(one.service, config=config, on_node="w2")
        (far,), (near,) = one.engine.list_creatures(), engine.list_creatures()
        await one.service.connect(near.creature_id, far.creature_id, channel="talk")

        await one.leave()
        context = ToolContext(
            agent_name="near",
            creature_id=near.creature_id,
            session=None,
            working_dir=tmp_path,
            environment=near.agent.environment,
        )
        args = {"channel": "talk", "message": "a word to you"}
        sent = await SendChannelTool()._execute(args, context=context)
        assert json.loads(sent.get_text_output())["held_for"] == ["w1"]
        await one.come_back()
        await wait_until(lambda: "a word to you" in read_by(far), timeout=10)


async def test_the_time_of_a_quiet_machine_is_kept_up(tmp_path, monkeypatch):
    """A host that is killed has no other moment to write it."""
    monkeypatch.setattr(known_machines, "SEEN_EVERY", 0.05)
    async with host_and_worker(tmp_path, monkeypatch) as one:
        await _session(one, "far")
        file = one.sessions / ".kt-machines.json"
        await wait_until(file.exists, timeout=10)
        for _again in range(2):
            now = time.time()
            await wait_until(lambda: read_json(file)[0]["seen"] > now, timeout=10)


async def test_the_sessions_of_a_machine_are_kept_as_they_come_and_go(
    tmp_path, monkeypatch
):
    """A host may be killed before anybody asks again what the machine runs."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        file = one.sessions / ".kt-machines.json"

        def kept():
            rows = read_json(file) if file.exists() else []
            return {session_id for row in rows for session_id in row["sessions"]}

        first = await _session(one, "far")
        await wait_until(lambda: kept() == {first}, timeout=10)
        # What was asked when the machine joined is answered by now.
        second = await _session(one, "farther")
        await wait_until(lambda: kept() == {first, second}, timeout=10)
        (gone,) = [c for c in one.engine.list_creatures() if c.graph_id == second]
        await one.service.remove_creature(gone.creature_id)
        await wait_until(lambda: kept() == {first}, timeout=10)


@pytest.mark.parametrize("what", ["ended", "deleted", "taken"])
async def test_who_has_no_session_left_is_not_expected(tmp_path, monkeypatch, what):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        session_id = await _session(one, "far")
        copy = one.service.mirror.path_of(session_id)
        await one.leave()
        await one.node.stop()
        if what == "deleted":
            one.service.mirror.close()
            for file in copy.parent.glob(f"{copy.name}*"):
                file.unlink()
        else:
            store = SessionStore(copy)
            if what == "ended":
                store.set_conversation_open(False)
            else:
                store.meta["on_node"] = "w2"
            store.close(update_status=False)
        await one.restart_host()
        assert _away(one) == {}


async def test_another_server_on_the_same_folder_keeps_its_machines(
    tmp_path, monkeypatch
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        monkeypatch.setattr(run_state, "SERVER_KEY", "port:1")
        session_id = await _session(one, "far")
        await one.leave()
        await one.restart_host()
        assert _away(one)["w1"]["sessions"] == [session_id]
        await one.node.service.shutdown()

        monkeypatch.setattr(run_state, "SERVER_KEY", "port:2")
        await one.restart_host()
        assert _away(one) == {}
        await one.come_back()
        await wait_until(lambda: session_id in _listed(one), timeout=10)
        await one.leave()
        await one.restart_host()
        rows = json.loads((one.sessions / ".kt-machines.json").read_text("utf-8"))
        assert [row["server"] for row in rows] == ["port:1", "port:2"]
