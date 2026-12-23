"""Unit tests for the calls ktui makes to the server of an attached session."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from kohakuterrarium.builtins.ktui.channels import ChannelView
from kohakuterrarium.builtins.ktui.pages.graph.growth import Growth, growth
from kohakuterrarium.builtins.cli_rich.dialogs.drive.format import project_view
from kohakuterrarium.builtins.ktui.pages.work.goals import _history
from kohakuterrarium.builtins.ktui.remote_drives import RemoteDrives, view_of
from kohakuterrarium.builtins.ktui.remote_errors import RemoteError
from kohakuterrarium.builtins.ktui.remote_parts import RemoteChannel
from kohakuterrarium.builtins.ktui.remote_proxies import RemoteCreature, RemoteEngine
from kohakuterrarium.terrarium.drive.requests import DrivePatch


class _Session:
    session_id = "s1"

    def __init__(self, error=None):
        self.error = error
        self.calls = []

    async def get(self, path, **params):
        self.calls.append((path, params))
        if self.error is not None:
            raise self.error
        return {"text": "x"}

    async def patch(self, path, body=None):
        self.calls.append((path, body))

    post = put = delete = patch

    async def refresh_creatures(self):
        self.calls.append("read again")


async def test_job_output_reads_on_and_an_unknown_job_is_none():
    session = _Session()
    engine = RemoteEngine(session)
    assert await engine.remote_job_output("c", "j", None) == {"text": "x"}
    await engine.remote_job_output("c", "j", 40)
    path = "/api/sessions/s1/creatures/c/jobs/j/output"
    assert session.calls == [(path, {}), (path, {"after": 40})]

    session.error = RemoteError("no such job", 404)
    assert await engine.remote_job_output("c", "j", None) is None
    session.error = RemoteError("server not reachable")
    with pytest.raises(RemoteError):
        await engine.remote_job_output("c", "j", None)


async def test_a_goal_edit_sends_only_what_changed():
    session = _Session()
    await RemoteDrives(session).update_drive(
        "d1", DrivePatch(title="new"), expected_revision=3, actor=None
    )
    path, body = session.calls[0]
    assert path.endswith("/drives/d1")
    assert body == {"title": "new", "expected_revision": 3}


async def test_a_goal_from_the_server_says_who_changed_it(monkeypatch):
    change = {"what": "resumed", "by": "creature:c", "at": "2026-12-23T10:32:00+00:00"}
    row = {"drive_id": "d1", "status": "active", "status_change": change}
    assert project_view(view_of(row))["status_change"] == change
    session = _Session()
    entry = {
        "actor": "user:local",
        "before_status": "active",
        "after_status": "paused",
        "created_at": "2026-12-23T10:30:00+00:00",
    }

    async def get(path, **_):
        assert path.endswith("/drives/d1/audit")
        return {"audit": [entry]}

    monkeypatch.setattr(session, "get", get, raising=False)
    [line] = _history(await RemoteDrives(session).list_drive_audit("d1"), {})
    assert line.endswith("active → paused · the user")


async def test_the_team_edits_reach_the_routes_of_the_server():
    session = _Session()
    engine = RemoteEngine(session)
    await engine.remove_creature("c")
    await engine.remove_creature("c", subtree=True)
    await engine.set_spawn_budget("c", first="unlimited", ratio=0.25)
    await engine.update_channel("s1", "a b", closed=True)
    active, topology = "/api/sessions/active/s1", "/api/sessions/topology/s1"
    assert session.calls[::2] == [
        (f"{active}/creatures/c", None),
        (f"{active}/creatures/c?subtree=true", None),
        (f"{active}/creatures/c/spawn", {"first": "unlimited", "ratio": 0.25}),
        (f"{topology}/channels/a%20b", {"closed": True}),
    ]
    assert set(session.calls[1::2]) == {"read again"}


async def test_agents_outside_kt_go_through_the_guest_routes():
    session = _Session()
    engine = RemoteEngine(session)
    await engine.guests()
    await engine.invite_guest(True)
    await engine.remove_guest("g1")
    guests = "/api/sessions/s1/guests"
    assert session.calls == [
        (guests, {}),
        (f"{guests}/invitations", {"privileged": True}),
        (f"{guests}/g1", None),
        "read again",
    ]
    creature = RemoteCreature(session, {"creature_id": "g1", "guest": {"waiting": 1}})
    assert creature.guest == {"waiting": 1}
    creature.update({"creature_id": "g1", "guest": {"waiting": 0}})
    assert creature.guest == {"waiting": 0}


def test_a_creature_in_a_server_says_what_it_may_spawn():
    told = {"limit": 8, "child_limit": 4, "first": 16, "ratio": 0.5, "generation": 2}
    info = {"creature_id": "c", "spawn": told}
    creature = RemoteCreature(_Session(), info)
    assert growth(creature) == Growth(False, 8, 4, 16, 0.5)
    creature.update({**info, "spawn": {"child_generations": 1, "total": 20}})
    assert growth(creature) is None, "limits of another kind"
    creature.update({"creature_id": "c"})
    assert growth(creature) is None, "a server that does not say"


async def test_a_channel_message_names_the_machines_that_do_not_have_it():
    answers = [
        {"message_id": "m1", "held_for": ["desk"], "not_delivered_to": ["lab"]},
        {"message_id": "m2"},
    ]
    session = SimpleNamespace(session_id="s1", post=AsyncMock(side_effect=answers))
    channel, notify = RemoteChannel(session, "news", []), Mock()
    view = SimpleNamespace(
        _channel=lambda: channel, shell=SimpleNamespace(app=Mock(notify=notify))
    )
    await ChannelView.send(view, "hello")
    path, body = session.post.await_args.args
    assert path == "/api/sessions/topology/s1/channels/news/send"
    assert body == {"content": "hello", "sender": "human"}
    [(said, level)] = [call.args for call in notify.call_args_list]
    assert "not on desk yet" in said and "not delivered to lab" in said
    assert level == "warning"
    await ChannelView.send(view, "again")
    assert notify.call_count == 1
