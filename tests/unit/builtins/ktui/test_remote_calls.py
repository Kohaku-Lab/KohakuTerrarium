"""Unit tests for the calls ktui makes to the server of an attached session."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from kohakuterrarium.builtins.ktui.channels import ChannelView
from kohakuterrarium.builtins.ktui.remote_drives import RemoteDrives
from kohakuterrarium.builtins.ktui.remote_errors import RemoteError
from kohakuterrarium.builtins.ktui.remote_parts import RemoteChannel
from kohakuterrarium.builtins.ktui.remote_proxies import RemoteEngine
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
