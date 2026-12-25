"""A widget drawn for a terminal: a card with one action per control, and its prompts."""

import asyncio
from types import SimpleNamespace

from kohakuterrarium.builtins.kt_ui.terminal import TerminalUiRenderer
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.testing.output import OutputRecorder

SPEC = {
    "title": "Bill splitter",
    "state": {"total": 120, "people": 3, "tip": 10, "rounded": False, "score": 2},
    "computed": {"each": "round(total * (1 + tip / 100) / people, 2)"},
    "root": {
        "type": "stack",
        "children": [
            {"type": "number", "label": "Total", "bind": "total"},
            {
                "type": "select",
                "label": "Tip",
                "bind": "tip",
                "options": [
                    {"value": 0, "label": "none"},
                    {"value": 10, "label": "10"},
                    {"value": 20, "label": "20"},
                ],
            },
            {"type": "toggle", "label": "Round", "bind": "rounded"},
            {"type": "rating", "label": "Score", "bind": "score", "max": 4},
            {"type": "stat", "label": "Each pays", "value": "{{ fmt(each, 2) }}"},
            {"type": "button", "label": "One more", "set": {"people": "people + 1"}},
            {
                "type": "button",
                "label": "Send",
                "send": "result",
                "data": {"each": "{{ each }}"},
            },
        ],
    },
}


class _Terminal(OutputRecorder):
    """A terminal: what is on it, and a person who chooses and types."""

    def __init__(self):
        super().__init__()
        self.drawn, self.taken_away, self.received = [], [], []
        self.renderer = TerminalUiRenderer(
            get_service=lambda: self.router.widgets,
            present=lambda event, replies: self.drawn.append((event, replies)),
            retract=self.taken_away.append,
            source=self,
        )
        self.router = OutputRouter(self)
        self.router.widgets.bind_agent(SimpleNamespace(inject_event=self._receive))

    def ui_renderers(self):
        return {"kt.ui": 1}

    async def on_widget(self, event):
        if self.renderer.handles(event):
            self.renderer.on_widget(event)

    async def _receive(self, event):
        self.received.append(event)

    async def open(self, spec=SPEC, interactive=True):
        self.handle = await self.router.widgets.open(
            "kt.ui",
            spec,
            state=dict(spec["state"]),
            title=spec["title"],
            interactive=interactive,
        )
        return self.handle

    @property
    def shown(self):
        return self.drawn[-1][0]

    @property
    def labels(self):
        assert self.shown.type == "card"
        return [action["label"] for action in self.shown.payload["actions"]]

    def reply(self, action, values=None):
        event, replies = self.drawn[-1]
        return replies.submit_reply(UIReply(event.id, action, values or {}))

    async def choose(self, label):
        at = next(n for n, one in enumerate(self.labels) if one.startswith(label))
        assert self.reply(self.shown.payload["actions"][at]["id"])
        await self.router.widgets.drain()


async def test_the_card_says_all_and_has_one_action_per_control():
    terminal = _Terminal()
    await terminal.open()
    card = terminal.shown
    assert card.interactive and card.payload["title"] == "Bill splitter"
    assert "Each pays: 44.00" in card.payload["body"]
    assert "Score: ★★☆☆ (2/4)" in card.payload["body"]
    labels = ["Total: 120", "Tip: 10", "Round: false", "Score:", "One more", "Send"]
    assert len(terminal.labels) == len(labels)
    assert all(map(str.startswith, terminal.labels, labels))

    # one that is only shown can still be turned, but sends nothing
    await terminal.open(interactive=False)
    assert "Send" not in terminal.labels and "One more" in terminal.labels


async def test_what_is_chosen_or_typed_changes_the_widget():
    terminal = _Terminal()
    handle = await terminal.open()
    await terminal.choose("Tip")
    prompt = terminal.shown
    assert prompt.type == "selection" and prompt.payload["default"] == "1"
    assert [one["label"] for one in prompt.payload["options"]] == ["none", "10", "20"]
    assert terminal.reply("submit", {"selected": "2"})
    assert handle.state["tip"] == 20
    assert "Each pays: 48.00" in terminal.shown.payload["body"]

    await terminal.choose("Score")
    assert len(terminal.shown.payload["options"]) == 4
    assert terminal.reply("submit", {"selected": "3"})
    assert handle.state["score"] == 4

    for typed, total in [("abc", 120), (None, 120), ("90", 90)]:
        await terminal.choose("Total")
        assert terminal.shown.type == "ask_text"
        assert terminal.shown.payload["default"] == "120"
        terminal.reply("submit" if typed else "cancel", {"text": typed})
        assert handle.state["total"] == total
        assert isinstance(handle.state["total"], int)

    for state in (True, False):
        await terminal.choose("Round")
        assert handle.state["rounded"] is state


async def test_buttons_change_the_widget_or_reach_the_creature():
    terminal = _Terminal()
    handle = await terminal.open()
    await terminal.choose("One more")
    assert handle.state["people"] == 4
    assert "Each pays: 33.00" in terminal.shown.payload["body"]
    assert terminal.received == []
    await terminal.choose("Send")
    (event,) = terminal.received
    assert event.type == "widget_event" and event.context["origin"] == "renderer"
    assert event.context["data"] == {"each": 33.0}

    await terminal.open(
        {
            "title": "Form",
            "state": {"name": "kt", "n": 2},
            "root": {
                "type": "form",
                "send": "go",
                "submit": "Go",
                "data": {"extra": "{{ n * 2 }}"},
                "children": [{"type": "text_input", "label": "Name", "bind": "name"}],
            },
        }
    )
    await terminal.choose("Go")
    assert terminal.received[-1].context["data"] == {"name": "kt", "extra": 4}

    button = {"type": "button", "label": "Take {{ it }}", "set": {"chosen": "it"}}
    each = {"type": "each", "items": "['a', 'b']", "as": "it", "child": button}
    handle = await terminal.open(
        {"title": "Pick", "state": {"chosen": ""}, "root": each}
    )
    await terminal.choose("Take b")
    assert handle.state["chosen"] == "b"


async def test_an_older_card_takes_no_answer():
    terminal = _Terminal()
    await terminal.open()
    first, replies = terminal.drawn[-1]
    refused = replies.submit_reply_with_status(UIReply("nope", "c0"))
    assert refused == (False, "unknown")
    await terminal.choose("One more")
    assert replies.submit_reply(UIReply(first.id, "c0")) is False


async def test_the_card_follows_the_creature_and_other_clients():
    terminal = _Terminal()
    handle = await terminal.open()
    first = terminal.shown
    await handle.update(spec={**SPEC, "title": "New"}, state={"people": 6}, title="New")
    assert terminal.shown.payload["title"] == "New"
    assert "Each pays: 22.00" in terminal.shown.payload["body"]
    assert first.id in terminal.taken_away
    terminal.router.widgets.submit_state(handle.id, {"people": 2}, source="other")
    await terminal.router.widgets.drain()
    assert "Each pays: 66.00" in terminal.shown.payload["body"]

    # closed by the person, it comes back with news
    assert terminal.reply("cancel")
    await handle.update(state={"people": 5})
    assert terminal.labels

    await handle.close()
    assert terminal.labels == [] and terminal.shown.payload["footer"] == "closed"
    assert terminal.reply("c0") is False


async def test_waiting_for_an_answer_draws_a_card_only_when_there_is_none():
    terminal = _Terminal()
    handle = await terminal.open()
    for closed, cards in ((False, 1), (True, 2)):
        if closed:
            terminal.reply("cancel")
        waiting = asyncio.create_task(handle.wait({"result"}, timeout_s=0.05))
        assert await waiting is None
        assert len(terminal.drawn) == cards
