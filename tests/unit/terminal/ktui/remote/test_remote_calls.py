"""Unit tests for the calls ktui makes to the server of an attached session."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from kohakuterrarium.terminal.ktui.channels import ChannelView
from kohakuterrarium.terminal.ktui.around.outside import Outside
from kohakuterrarium.terminal.ktui.pages.graph.growth import Growth, growth
from kohakuterrarium.terminal.rich.dialogs.drive.format import project_view
from kohakuterrarium.terminal.ktui.pages.work.goals import _history
from kohakuterrarium.terminal.ktui.remote.session import RemoteSession
from kohakuterrarium.terminal.ktui.remote.drives import RemoteDrives, view_of
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.remote.resuming import resumed
from kohakuterrarium.terminal.ktui.remote.parts import RemoteChannel
from kohakuterrarium.terminal.ktui.remote.proxies import (
    RemoteAgent,
    RemoteCreature,
    RemoteEngine,
)
from kohakuterrarium.llm.discovery import words as discovery_words
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.terrarium.drive.requests import DrivePatch
from kohakuterrarium.terrarium.service.node import unanswered
from kohakuterrarium.utils.wording.language import prefer


class _Session:
    session_id = "s1"
    base_url = "http://box:9"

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


async def test_a_resume_is_followed_for_as_long_as_the_server_converts():
    """Fault caught: ktui gives up after its time for one answer, or says nothing."""
    at = {"operation": "op", "total": 100}
    answers = [
        {**at, "phase": "starting", "converts": False, "done": None, "seconds": 0},
        {**at, "phase": "migrating", "converts": True, "done": 43, "seconds": 72},
        {"session_id": "s1"},
    ]
    asked, shown = [], []

    async def post(path):
        asked.append(path)
        return answers[len(asked) - 1]

    def notify(text, *_args, key=None, **_kwargs):
        shown.append((key, text))

    assert await resumed(post, "/r", notify) == {"session_id": "s1"}
    assert asked == ["/r?wait=false", "/r?operation=op", "/r?operation=op"]
    # The newest takes the place of the one before.
    assert len({key for key, _ in shown}) == 1
    assert "43%" in shown[-1][1] and "1:12" in shown[-1][1]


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
    await engine.update_channel("s1", "a b", attention={"mode": "named"})
    active, topology = "/api/sessions/active/s1", "/api/sessions/topology/s1"
    assert session.calls[::2] == [
        (f"{active}/creatures/c", None),
        (f"{active}/creatures/c?subtree=true", None),
        (f"{active}/creatures/c/spawn", {"first": "unlimited", "ratio": 0.25}),
        (f"{topology}/channels/a%20b", {"closed": True}),
        (f"{topology}/channels/a%20b", {"attention": {"mode": "named"}}),
    ]
    assert set(session.calls[1::2]) == {"read again"}


class _Kt:
    """The KT of an attached session: what it was asked, and its ``answers``."""

    def __init__(self, session, answers):
        self.session, self.answers, self.calls = session, answers, []

    async def url(self):
        return "http://box:9"

    async def get(self, path):
        answer = self.answers[path]
        if isinstance(answer, Exception):
            raise answer
        return answer

    async def post(self, path, body):
        self.calls.append((path, body))

    async def delete(self, path):
        self.calls.append((path, None))


async def test_agents_outside_kt_go_through_the_guest_routes():
    session = _Session()
    guests, managing = "/api/sessions/s1/guests", "/api/symbionts"
    left = {"id": "m0", "name": "gone", "left": 5.0}
    here = {"id": "m1", "name": "claude", "left": None}
    other = {"guests": [{"guest_id": "g2"}], "invitations": []}
    answers = {
        guests: {"guests": [{"guest_id": "g1"}], "invitations": []},
        managing: {"symbionts": [left, here], "invitations": [{"guest_id": "m2"}]},
        "/api/sessions/active": [
            {"session_id": one, "name": f"of {one}"} for one in ("s1", "s2", "s3")
        ],
        "/api/sessions/s2/guests": other,
        "/api/sessions/s3/guests": RemoteError("it has ended", 404),
    }
    kt = _Kt(session, answers)
    outside = Outside(kt)
    listed = await outside.guests()
    assert [g["guest_id"] for g in listed["guests"]] == ["g1", "m1"]
    assert listed["guests"][1]["whole_kt"] and listed["invitations"][0]["whole_kt"]
    assert listed["manageable"]
    everywhere = (await outside.guests(everywhere=True))["guests"]
    assert everywhere[2:] == [
        {"guest_id": "g2", "session": "of s2", "session_id": "s2"}
    ]
    # A laboratory host is managed by nobody; any other failure is told.
    answers[managing] = RemoteError("a laboratory host", 409)
    listed = await outside.guests()
    assert not listed["manageable"] and len(listed["guests"]) == 1
    answers[managing] = RemoteError("broken", 500)
    with pytest.raises(RemoteError):
        await outside.guests()

    await outside.invite_guest(True)
    await outside.invite_manager()
    await outside.remove_manager("m1")
    await outside.remove_guest("g1")
    await outside.remove_guest("g2", "s2")
    assert kt.calls == [
        (f"{guests}/invitations", {"privileged": True, "at": "http://box:9"}),
        (f"{managing}/invitations", {"at": "http://box:9"}),
        (f"{managing}/m1", None),
        (f"{guests}/g1", None),
        ("/api/sessions/s2/guests/g2", None),
    ]
    assert session.calls == ["read again", "read again"]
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


async def test_a_command_is_answered_in_the_language_of_the_computer(monkeypatch):
    monkeypatch.setenv("LC_ALL", "ko_KR.UTF-8")
    session = SimpleNamespace(
        post=AsyncMock(return_value={"output": "ok"}), refresh_creatures=AsyncMock()
    )
    session.session_id = "s1"
    agent = RemoteAgent(session, {"creature_id": "c1", "name": "alice"})
    result = await agent._try_slash_command_text("/status now")
    assert result.output == "ok"
    [(path, asked)] = [call.args for call in session.post.await_args_list]
    assert path == "/api/sessions/s1/creatures/c1/command"
    assert (asked["command"], asked["args"]) == ("status", "now")
    assert asked["language"] == "ko"


async def test_a_channel_message_names_the_machines_that_do_not_have_it():
    answers = [
        {"message_id": "m1", "held_for": ["desk"], "not_delivered_to": ["lab"]},
        {"message_id": "m2"},
    ]
    session = RemoteSession("http://kt", "s1")
    session.post = AsyncMock(side_effect=answers)
    channel, notify = RemoteChannel(session, "news", []), Mock()
    view = SimpleNamespace(
        _channel=lambda: channel,
        focused=False,
        answering=None,
        shell=SimpleNamespace(app=Mock(notify=notify)),
    )
    await ChannelView.send(view, "hello")
    path, body = session.post.await_args_list[0].args[:2]
    assert path == "/api/sessions/topology/s1/channels/news/send"
    assert (body["content"], body["sender"]) == ("hello", "human")
    [(said, level)] = [call.args for call in notify.call_args_list]
    assert "not on desk yet" in said and "not delivered to lab" in said
    assert level == "warning"
    await ChannelView.send(view, "again")
    assert notify.call_count == 1


@pytest.mark.parametrize(
    ("code", "machine", "german"),
    [
        (unanswered.ADD_CUT, "box", "Die Verbindung zu box brach ab"),
        (unanswered.ADD_SLOW, "box", "box braucht lange, um diese Kreatur"),
        (unanswered.ADD_CUT, "_host", "Der Prozess, in dem die Kreaturen laufen, end"),
        (unanswered.SLOW, "_host", "Der Prozess, in dem die Kreaturen laufen, brau"),
        (unanswered.STARTING, "_host", "Der Prozess, in dem die Kreaturen laufen, st"),
    ],
)
async def test_a_call_nobody_answered_is_told_in_the_users_words(code, machine, german):
    told = unanswered.not_answered(code, machine)
    answer = httpx.Response(502, json=told.payload())
    session = RemoteSession("http://server", "s1", token="")
    await session.http.aclose()
    session.http = httpx.AsyncClient(
        base_url="http://server", transport=httpx.MockTransport(lambda _: answer)
    )
    async with session.http:
        with pytest.raises(RemoteError) as said:
            await session.engine.adding.add("@kt-biome/creatures/general", None)
        assert str(said.value) == str(told)
        prefer("de")
        try:
            with pytest.raises(RemoteError, match=f"^{german}"):
                await session.engine.adding.add("@kt-biome/creatures/general", None)
        finally:
            prefer(None)


@pytest.mark.parametrize(
    ("status", "body", "german"),
    [
        (400, {"json": {"detail": "own words"}}, "own words"),
        (
            409,
            {"json": {"detail": f"{discovery_words.NO_GROK}\nIt answered: HTTP 401"}},
            "Bei Grok ist niemand angemeldet. Melde dich an und lies die Liste noch "
            "einmal ein.\nSeine Antwort: HTTP 401",
        ),
        (404, {"json": {"detail": "Not Found"}}, "der Server hat mit 404 geantwortet"),
        (502, {"text": "<h1>proxy</h1>"}, "der Server hat mit 502 geantwortet"),
    ],
)
async def test_a_refusal_is_told_without_its_number(status, body, german):
    """The number is said only where the server gave no words."""
    session = RemoteSession("http://server", "s1", token="")
    await session.http.aclose()
    session.http = httpx.AsyncClient(
        base_url="http://server",
        transport=httpx.MockTransport(lambda _: httpx.Response(status, **body)),
    )
    prefer("de")
    try:
        async with session.http:
            with pytest.raises(RemoteError) as said:
                await session.get("/api/anything")
    finally:
        prefer(None)
    assert (str(said.value), said.value.status) == (german, status)


async def test_a_typed_answer_that_did_not_arrive_is_shown_again():
    session = RemoteSession("http://server", "s1", token="")
    noted = []
    session.on_state = lambda level, text: noted.append(text)
    scout = RemoteCreature(session, {"creature_id": "c1", "name": "scout"})
    session.creatures = {"c1": scout}
    router = scout.agent.output_router
    for event_id, status in (("e1", "accepted"), ("e2", "unknown")):
        values = {"text": f"typed for {event_id}"}
        router.submit_reply_with_status(UIReply(event_id, "submit", values))
        await session.dispatch(
            {"type": "ui_reply_ack", "event_id": event_id, "status": status}
            | {"source": "scout"}
        )
    await session.http.aclose()
    assert noted == ["your answer did not arrive: typed for e2"]
