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
from kohakuterrarium.session.output.output import SessionOutput
from kohakuterrarium.session.history.replay import select_live_event_ids
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.carried import CARRIED
from kohakuterrarium.testing.output import OutputRecorder


def _sink(tmp_path, *, capture_activity=True):
    store = SessionStore(str(tmp_path / "w.kohakutr"))
    return store, SessionOutput("alice", store, None, capture_activity=capture_activity)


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


async def test_widget_events_are_recorded_as_typed_rows(tmp_path):
    store, out = _sink(tmp_path)
    for event in EVENTS:
        await out.on_widget(event)
    await out.drain()
    rows = [e for e in store.get_events("alice") if e["type"].startswith("widget")]
    assert [r["type"] for r in rows] == [
        "widget",
        "widget_update",
        "widget_state",
        "widget_message",
        "widget_close",
    ]
    opened = rows[0]
    assert opened["widget_id"] == "w1" and opened["renderer"] == "kt.app"
    assert opened["surface"] == "canvas" and opened["interactive"] is True
    assert opened["spec"] == {"document_url": "a"} and opened["routing"] == "agent"
    assert rows[1]["patch"] == {"state": {"b": 2}}
    assert rows[2]["state"] == {"a": 1, "b": 2, "c": 3}
    assert rows[3]["origin"] == "app" and rows[3]["routed_to"] == "agent"
    assert all(r["widget_id"] == "w1" for r in rows)


async def test_recorded_rows_rebuild_the_registry(tmp_path):
    store, out = _sink(tmp_path)
    for event in EVENTS[:4]:
        await out.on_widget(event)
    await out.drain()
    registry = WidgetRegistry()
    assert registry.restore(store.get_events("alice")) == 1
    record = registry.get("w1")
    assert record.renderer == "kt.app" and record.title == "Planner"
    assert record.state == {"a": 1, "b": 2, "c": 3} and record.closed is False


async def test_nothing_is_recorded_without_activity_capture(tmp_path):
    store, out = _sink(tmp_path, capture_activity=False)
    for event in EVENTS:
        await out.on_widget(event)
    await out.drain()
    assert not [e for e in store.get_events("alice") if e["type"].startswith("widget")]


async def test_inline_ui_state_is_recorded_with_its_block_address(tmp_path):
    store, out = _sink(tmp_path)
    payload = {"ui_turn": 2, "ui_branch": 1, "block": "0a1b2c3d.0", "state": {"n": 4}}
    await out.on_widget(
        OutputEvent(type="inline_ui_state", id="2:1:0a1b2c3d.0", payload=payload)
    )
    await out.drain()
    (row,) = [e for e in store.get_events("alice") if e["type"] == "inline_ui_state"]
    assert {k: row[k] for k in payload} == payload
    store.close()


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


async def test_a_resume_closes_the_questions_nobody_waits_for(tmp_path):
    path = str(tmp_path / "w.kohakutr")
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


async def test_a_question_somebody_waits_for_survives_a_new_store(tmp_path):
    """A merge or split moves a live agent to another file while it asks."""
    store = SessionStore(str(tmp_path / "w.kohakutr"))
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
    store.close()


async def test_a_late_answer_closes_a_question_left_open(tmp_path):
    """A session that runs since before its questions were closed on resume."""
    store = SessionStore(str(tmp_path / "w.kohakutr"))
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
    store.close()


@pytest.mark.parametrize("later", [True, False])
async def test_a_close_counts_in_every_branch_that_shows_the_card(tmp_path, later):
    store = SessionStore(str(tmp_path / "w.kohakutr"))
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
    store.close()


async def test_a_repeated_row_does_not_open_a_closed_question(tmp_path):
    store = SessionStore(str(tmp_path / "w.kohakutr"))
    row = {"widget_id": "ask_1", "renderer": "kt.ask_text", "interactive": True}
    store.append_event("alice", "widget", row)
    assert store.open_questions("alice") == ["ask_1"]
    store.append_event("alice", "widget_close", {"widget_id": "ask_1"})
    store.append_event("alice", "widget", {**row, CARRIED: True})
    assert store.open_questions("alice") == []
    registry = WidgetRegistry()
    registry.restore(store.get_events("alice"))
    assert registry.get("ask_1").closed
    store.close()
