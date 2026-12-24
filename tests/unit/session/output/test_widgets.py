"""Unit tests for :mod:`kohakuterrarium.session.output.widgets`.

Widget events land as typed session rows, and those rows rebuild a
:class:`WidgetRegistry` with the same state.
"""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.modules.output.widgets.service import WidgetMessage, WidgetRegistry
from kohakuterrarium.session.history.replay import select_live_event_ids
from kohakuterrarium.session.output.output import SessionOutput
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.carried import CARRIED
from kohakuterrarium.testing.output import OutputRecorder


@pytest.fixture
def path(tmp_path):
    return str(tmp_path / "w.kohakutr")


@pytest.fixture
def store(path):
    store = SessionStore(path)
    yield store
    store.close()


EVENTS = [
    OutputEvent(
        type="widget",
        id="w1",
        surface="canvas",
        interactive=True,
        payload={
            "renderer": "kt.app",
            "version": 1,
            "title": "Planner",
            "spec": {"document_url": "a"},
            "state": {"a": 1},
            "fallback": "Planner (web)",
            "routing": "agent",
        },
    ),
    OutputEvent(
        type="widget", id="w1", update_target="w1", payload={"state": {"b": 2}}
    ),
    # A wait flag is live-only and is never part of the history.
    OutputEvent(type="widget", id="w1", update_target="w1", payload={"awaiting": True}),
    OutputEvent(
        type="widget_state",
        id="w1",
        update_target="w1",
        payload={"state": {"a": 1, "b": 2, "c": 3}},
    ),
    OutputEvent(
        type="widget_message",
        id="w1",
        update_target="w1",
        payload={"name": "go", "data": {"x": 1}, "origin": "app", "routed_to": "agent"},
    ),
    OutputEvent(type="widget_close", id="w1", update_target="w1"),
]


async def test_a_widget_is_recorded_and_rebuilt_from_its_rows(record):
    log = record()
    for event in EVENTS:
        await log.out.on_widget(event)
    rows = await log.rows()
    assert [row["type"] for row in rows] == [
        "widget",
        "widget_update",
        "widget_state",
        "widget_message",
        "widget_close",
    ]
    assert {row["widget_id"] for row in rows} == {"w1"}
    assert rows[1]["patch"] == {"state": {"b": 2}}
    assert rows[2]["state"] == {"a": 1, "b": 2, "c": 3}
    sent = {name: rows[3][name] for name in ("name", "data", "origin", "routed_to")}
    assert sent == EVENTS[4].payload

    registry = WidgetRegistry()
    assert registry.restore(rows[:-1]) == 1
    widget = registry.get("w1")
    assert (widget.renderer, widget.title) == ("kt.app", "Planner")
    assert (widget.surface, widget.interactive) == ("canvas", True)
    assert (rows[0]["spec"], widget.routing) == ({"document_url": "a"}, "agent")
    assert widget.state == {"a": 1, "b": 2, "c": 3} and not widget.closed


async def test_nothing_is_recorded_without_activity_capture(record):
    log = record(capture_activity=False)
    for event in EVENTS:
        await log.out.on_widget(event)
    assert await log.rows() == []


async def test_inline_ui_state_is_recorded_with_its_block_address(record):
    log = record()
    payload = {"ui_turn": 2, "ui_branch": 1, "block": "0a1b2c3d.0", "state": {"n": 4}}
    await log.out.on_widget(
        OutputEvent(type="inline_ui_state", id="2:1:0a1b2c3d.0", payload=payload)
    )
    [row] = await log.rows("inline_ui_state")
    assert {name: row[name] for name in payload} == payload


async def test_a_question_is_recorded_with_its_answer_and_progress_is_not(record):
    log = record()
    router = OutputRouter(log.out)
    question = OutputEvent(
        type="confirm", id="c1", interactive=True, payload={"prompt": "Continue?"}
    )
    wait = asyncio.create_task(router.emit_and_wait(question))
    await asyncio.sleep(0)
    router.submit_reply(UIReply(event_id="c1", action_id="yes", values={"why": "ok"}))
    await wait
    for place, value in (({"id": "p1"}, 1), ({"update_target": "p1"}, 2)):
        await router.emit(OutputEvent(type="progress", payload={"v": value}, **place))
    await router.emit(OutputEvent(type="ui_supersede", payload={"event_id": "p1"}))
    asked, answered = await log.rows("widget", "widget_update", "widget_close")
    assert (asked["widget_id"], asked["renderer"]) == ("c1", "kt.confirm")
    assert asked["interactive"] is True and asked["spec"] == {"prompt": "Continue?"}
    assert (answered["widget_id"], answered["reason"]) == ("c1", "replied")
    assert (answered["action_id"], answered["values"]) == ("yes", {"why": "ok"})


class _Widgets(OutputRecorder):
    """An output that draws every widget and takes answers."""

    supports_interactive = True

    def ui_renderers(self):
        return {"kt.view": 1, "kt.app": 1}

    async def on_widget(self, event):
        return None


def _agent(store, *, turn=1, branch=1):
    """An agent as the session sees it, attached to ``store``."""
    router = OutputRouter(_Widgets())
    agent = SimpleNamespace(
        config=SimpleNamespace(name="alice"),
        output_router=router,
        session_store=store,
        _turn_index=turn,
        _branch_id=branch,
        _parent_branch_path=[(t, 1) for t in range(1, turn)],
    )
    router.widgets.bind_agent(agent)
    out = SessionOutput("alice", store, agent)
    router.add_secondary(out, first=True)
    return agent, out


def _question(event_id, kind="ask_text"):
    return OutputEvent(
        type=kind, id=event_id, interactive=True, payload={"prompt": "Which one?"}
    )


def _closes(store):
    rows = [e for e in store.get_events("alice") if e["type"] == "widget_close"]
    return {row["widget_id"]: row for row in rows}


async def _crash_while_waiting(path):
    """Leave a session as a killed process does: every question open, no close."""
    store = SessionStore(path)
    agent, out = _agent(store)
    widgets = agent.output_router.widgets
    waits = [
        asyncio.create_task(agent.output_router.emit_and_wait(_question(name, kind)))
        for name, kind in (("ask_1", "ask_text"), ("permgate_1", "confirm"))
    ]
    waits.append(
        asyncio.create_task(
            widgets.ask("kt.view", {}, names={"result"}, timeout_s=None, routing="drop")
        )
    )
    page = await widgets.open("kt.app", {"document_url": "a"})
    await agent.output_router.emit(
        OutputEvent(type="card", id="card_1", payload={"title": "Done"})
    )
    await asyncio.sleep(0)
    await out.drain()
    asked = next(r.widget_id for r in widgets.registry.waiting())
    agent.output_router.remove_secondary(out)
    for wait in waits:
        wait.cancel()
    await asyncio.gather(*waits, return_exceptions=True)
    store.append_event(
        "alice",
        "confirm",
        {"ui_event_id": "old_1", "interactive": True, "payload": {"prompt": "?"}},
        turn_index=1,
        branch_id=1,
    )
    store.close()
    return asked, page.id


async def test_a_resume_closes_the_questions_nobody_waits_for(path):
    asked, page = await _crash_while_waiting(path)

    store = SessionStore(path)
    assert not _closes(store)
    agent, out = _agent(store, turn=2)
    await out.drain()
    closes = _closes(store)
    assert set(closes) == {"ask_1", "permgate_1", asked, "old_1"}
    assert {row["reason"] for row in closes.values()} == {"cancelled"}
    # A page a tool opened stays in use, and a plain card never asked.
    assert not agent.output_router.widgets.find(page).closed
    count = len(store.get_events("alice"))
    store.close()

    store = SessionStore(path)
    _, out = _agent(store, turn=2)
    await out.drain()
    assert len(store.get_events("alice")) == count
    store.close()


async def test_a_question_somebody_waits_for_survives_a_new_store(store):
    """A merge or split moves a live agent to another file while it asks."""
    agent, out = _agent(store)
    wait = asyncio.create_task(agent.output_router.emit_and_wait(_question("ask_1")))
    await asyncio.sleep(0)
    await out.drain()
    agent.output_router.remove_secondary(out)
    again = SessionOutput("alice", store, agent)
    agent.output_router.add_secondary(again, first=True)
    await again.drain()
    assert not _closes(store)
    reply = UIReply(event_id="ask_1", action_id="submit", values={"text": "b"})
    assert agent.output_router.submit_reply(reply)
    assert (await wait).values == {"text": "b"}
    await again.drain()
    assert _closes(store)["ask_1"]["reason"] == "replied"


async def test_a_late_answer_closes_a_question_left_open(store):
    """A session that runs since before its questions were closed on resume."""
    agent, out = _agent(store, turn=3)
    widgets = agent.output_router.widgets
    rows = {"ask_1": {"renderer": "kt.ask_text"}, "w_1": {"renderer": "kt.view"}}
    for widget_id, row in rows.items():
        store.append_event(
            "alice",
            "widget",
            {"widget_id": widget_id, "interactive": True, "asks": True, **row},
            turn_index=1,
            branch_id=1,
        )
    reply = UIReply(event_id="ask_1", action_id="cancel")
    submit = agent.output_router.submit_reply_with_status
    assert submit(reply) == (False, "unknown")
    assert submit(reply) == (False, "unknown")
    assert submit(UIReply(event_id="nope", action_id="x")) == (False, "unknown")
    assert widgets.submit_message(WidgetMessage("w_1", "result")) == "unknown"
    await out.drain()
    closes = [e for e in store.get_events("alice") if e["type"] == "widget_close"]
    assert [row["widget_id"] for row in closes] == ["ask_1", "w_1"]
    assert {row["reason"] for row in closes} == {"cancelled"}


@pytest.mark.parametrize("later", [True, False])
async def test_a_close_counts_in_every_branch_that_shows_the_card(store, later):
    agent, out = _agent(store)
    wait = asyncio.create_task(agent.output_router.emit_and_wait(_question("ask_1")))
    await asyncio.sleep(0)
    if later:
        agent._turn_index, agent._parent_branch_path = 2, [(1, 1)]
    agent.output_router.submit_reply(UIReply(event_id="ask_1", action_id="submit"))
    await wait
    await out.drain()
    # Turn 2 is answered again: its first branch is no longer shown.
    store.append_event(
        "alice",
        "user_message",
        {"content": "again"},
        turn_index=2,
        branch_id=2,
        parent_branch_path=[(1, 1)],
    )
    events = store.get_events("alice")
    live = select_live_event_ids(events)
    shown = [e["type"] for e in events if e["event_id"] in live]
    assert shown == ["widget", "widget_close", "user_message"]


async def test_a_repeated_row_does_not_open_a_closed_question(store):
    row = {"widget_id": "ask_1", "renderer": "kt.ask_text", "interactive": True}
    store.append_event("alice", "widget", row)
    assert store.open_questions("alice") == ["ask_1"]
    store.append_event("alice", "widget_close", {"widget_id": "ask_1"})
    store.append_event("alice", "widget", {**row, CARRIED: True})
    assert store.open_questions("alice") == []
    registry = WidgetRegistry()
    registry.restore(store.get_events("alice"))
    assert registry.get("ask_1").closed
