"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.interactions`, on a real test app."""

import asyncio
import os
import time
from types import SimpleNamespace

import pytest
from kohakutui import App
from kohakutui.ui import Composer

import kohakuterrarium.builtins.ktui.interactions as mod
from kohakuterrarium.builtins.ktui.interactions import Interactions
from kohakuterrarium.builtins.ktui.pending import REPORTS_DRAFT
from kohakuterrarium.builtins.plugins.permgate.asking import LET_THROUGH
from kohakuterrarium.modules.output.event import OutputEvent, UIReply


class _View:
    name = "probe"

    def __init__(self):
        self.rendered: list[tuple] = []

    def render(self, *args) -> None:
        self.rendered.append(args)

    def job(self, _job_id):
        return None

    # messages typed while a turn ran
    waiting: list[str] = []

    def unqueue_text(self, text: str) -> bool:
        return text in self.waiting


class _Router:
    def __init__(self, accept: bool = True):
        self.replies: list[UIReply] = []
        self.accept = accept

    def submit_reply_with_status(self, reply: UIReply) -> tuple[bool, str]:
        self.replies.append(reply)
        return self.accept, "applied" if self.accept else "superseded"


class _Shell:
    """The parts of ``KtuiShell`` the queue uses, on an app with an input box."""

    mode = "inline"
    multi = False

    def __init__(self, app: App):
        self.app = app
        self.view = _View()
        self.focused = self
        self.chrome = self
        self.composer = app.bottom.add(Composer(boxed=True))
        self.composer.focus()
        self.interactions = Interactions(self)

    async def dialog(self, spec, on_open=None, unseen=0.0):
        self.dialogs += 1
        try:
            return await self.app.run_dialog_async(spec, on_open=on_open, settle=unseen)
        finally:
            self.dialogs -= 1

    dialogs = 0
    # of the input
    composing = SimpleNamespace(has_draft=False)

    def refresh(self) -> None:
        pass

    def to_chat(self) -> None:
        pass

    # what the Work page shows, and what it was sent to
    reading = ""
    chosen = ""

    def reads(self, item: str) -> bool:
        return self.reading == item

    def beside_chat(self, columns: int) -> int:
        return 0

    def choose(self, item: str) -> None:
        self.chosen = item


@pytest.fixture
async def shell(monkeypatch):
    monkeypatch.setattr(mod, "SETTLE_SECONDS", 0.0)
    monkeypatch.setattr(mod, "FOLLOWS_SECONDS", 0.0)
    app = App(backend="test", size=(90, 30), interrupt="event")
    app.start()
    yield _Shell(app)
    app.stop()


def _ask(shell, event_id: str, router=None, detail: str = "ls", **kwargs) -> _Router:
    router = router or _Router()
    options = [{"id": i, "label": i.title()} for i in ("allow", "deny")]
    event = OutputEvent(
        type="confirm",
        interactive=True,
        id=event_id,
        payload={"prompt": f"Allow {event_id}?", "detail": detail, "options": options},
        **kwargs,
    )
    shell.interactions.add(event, router, shell.view)
    return router


def _ask_text(shell, event_id: str, router=None, **payload) -> _Router:
    router = router or _Router()
    payload = {"prompt": f"Which bucket for {event_id}?", **payload}
    event = OutputEvent(type="ask_text", interactive=True, id=event_id, payload=payload)
    shell.interactions.add(event, router, shell.view)
    return router


async def _type_answer(shell, text: str, shown: str) -> None:
    # The dialog of the last question may still be drawn.
    assert shell.app.sync(10)
    shell.interactions.open_current()
    await _until(lambda: "enter submit" in _screen(shell), "the dialog")
    shell.app.inject({"text": text})
    await _until(lambda: shown in _screen(shell), "the typed text")


async def _until(predicate, what: str) -> None:
    end = time.monotonic() + 10
    while not predicate():
        assert time.monotonic() < end, f"timed out: {what}"
        await asyncio.sleep(0.02)


def _screen(shell) -> str:
    return "\n".join(shell.app.screen())


async def test_every_key_goes_to_the_input_until_it_is_opened(shell):
    router = _ask(shell, "a")
    shell.app.inject({"text": "1 2 y n"}, {"paste": "\n2\n"}, {"text": "2" * 9})
    await _until(lambda: "2" * 9 in _screen(shell), "the draft")
    assert "F2 to answer" in _screen(shell) and "1 2 y n" in _screen(shell)
    assert router.replies == [] and shell.interactions.count == 1


async def test_the_notice_says_how_to_answer_in_the_language(shell, monkeypatch):
    monkeypatch.setenv("LC_ALL", "de_DE.UTF-8")
    _ask(shell, "a")
    _ask(shell, "b")
    hint = "F2 zum Antworten · alt+j zum nächsten"
    await _until(lambda: hint in _screen(shell), "the notice")
    shell.interactions.open_current()
    await _until(lambda: "unten antworten" in _screen(shell), "the opened one")


async def test_opened_it_declines_by_default_and_enter_answers(shell):
    router = _ask(shell, "a")
    shell.interactions.open_current()
    await _until(lambda: "› ✗  Deny" in _screen(shell), "the dialog")
    shell.app.inject({"key": "enter"})
    await _until(lambda: router.replies, "the reply")
    assert router.replies[0].action_id == "deny"
    assert shell.interactions.count == 0 and shell.interactions.current is None


async def test_with_a_message_begun_the_next_one_is_only_announced(shell):
    shell.composing = SimpleNamespace(has_draft=True)
    first, second = _ask(shell, "a"), _ask(shell, "b")
    shell.interactions.open_current()
    await _until(lambda: "› ✗  Deny" in _screen(shell), "the dialog")
    shell.app.inject({"key": "enter"})
    await _until(lambda: "Allow b?" in _screen(shell), "the second one")
    assert first.replies
    shell.app.inject({"key": "enter"}, {"text": "1x"})
    await _until(lambda: "1x" in _screen(shell), "the input has the keys")
    assert second.replies == []


async def test_what_a_creature_goes_on_without_never_opens_by_itself(
    shell, monkeypatch
):
    """Neither as the next one in the list nor as one that comes soon after an answer."""
    monkeypatch.setattr(mod, "FOLLOWS_SECONDS", 600)
    interactions, router = shell.interactions, _Router()

    def handed_in(number: int) -> None:
        asked = {"question_id": f"q_{number}", "title": f"Lamp {number}?"}
        event = OutputEvent(
            type="ask_text", interactive=True, id=f"q_{number}-1", payload=asked
        )
        interactions.add(event, router, shell.view)

    handed_in(1)
    _ask(shell, "a", router)
    interactions.open_current()
    await _until(lambda: "Allow a?" in _screen(shell) and shell.dialogs, "the dialog")
    assert "of 2" not in _screen(shell)
    shell.app.inject({"key": "enter"})
    await _until(lambda: router.replies and not shell.dialogs, "answered")
    handed_in(2)
    await asyncio.sleep(0.05)
    assert shell.dialogs == 0 and interactions.count == 2
    # One that is waited for still does.
    _ask(shell, "b", router)
    await _until(lambda: shell.dialogs == 1, "opened by itself")
    interactions.close()


async def test_an_open_one_answered_elsewhere_gives_the_keys_back(shell):
    _ask(shell, "a")
    second = _ask(shell, "b")
    shell.interactions.open_current()
    await _until(lambda: "› ✗  Deny" in _screen(shell), "the dialog")
    shell.interactions.supersede("a")
    await _until(lambda: "│ > " in _screen(shell), "the input box back")
    shell.app.inject({"key": "enter"}, {"text": "1x"})
    await _until(lambda: "1x" in _screen(shell), "the input has the keys")
    assert second.replies == [] and shell.interactions.current.id == "b"
    assert shell.view.rendered == [
        ("notice", "Allow a? · answered elsewhere", "muted", None)
    ]


async def test_the_answer_that_counted_is_named(shell):
    """Also when another one was already on its way from here."""
    theirs, ours = {"text": "theirs"}, {"text": "mine"}
    _ask(shell, "a")
    shell.interactions.answered("a", "deny", {})
    _ask_text(shell, "b")
    shell.interactions.answered("b", "submit", theirs)
    for event_id, counted in (("c", theirs), ("d", ours)):
        router = _ask_text(shell, event_id)
        await _type_answer(shell, "mine", "mine")
        shell.app.inject({"key": "enter"})
        await _until(lambda: router.replies, "the reply")
        shell.interactions.answered(event_id, "submit", counted)
    assert [text for _kind, text, *_ in shell.view.rendered] == [
        "Allow a? · answered elsewhere: Deny",
        "Which bucket for b? · answered elsewhere: theirs",
        "Which bucket for c? · answered elsewhere: theirs",
    ]


async def test_a_message_that_became_the_answer_is_not_called_another_ones(shell):
    shell.view.waiting = ["the blue one"]
    _ask_text(shell, "a")
    shell.interactions.answered("a", "submit", {"text": "the blue one"})
    assert shell.view.rendered[0][1] == "Which bucket for a? · the blue one"


async def test_enter_opens_what_waits_but_not_as_the_second_press(shell, monkeypatch):
    now = [100.0]
    monkeypatch.setattr(mod.time, "monotonic", lambda: now[0])
    router = _ask(shell, "a")
    press = shell.interactions.enter_pressed
    press(sent=True)
    for _ in range(4):
        now[0] += mod.AGAIN_SECONDS / 2
        press()
    await asyncio.sleep(0)
    assert shell.dialogs == 0, "held since the message was sent"
    now[0] += mod.AGAIN_SECONDS * 2
    press()
    await asyncio.sleep(0)
    assert shell.dialogs == 1 and router.replies == []
    shell.interactions.close()


async def test_who_is_away_is_answered_once_the_machine_is_back(shell):
    router = _ask(shell, "a")
    shell.interactions.open_current()
    await _until(lambda: "› ✗  Deny" in _screen(shell), "the dialog")
    router.away_at = "desk"
    shell.app.inject({"key": "enter"})
    hint = "answer once desk is back"
    await _until(lambda: f"{hint}" in _screen(shell), "the notice")
    shell.interactions.open_current()
    await _until(lambda: "│ > " in _screen(shell), "the input box back")
    assert router.replies == [] and shell.interactions.count == 1

    # One that can be answered is announced in its place.
    second = _ask(shell, "b")
    assert (shell.interactions.count, shell.interactions.answerable) == (2, 1)
    shell.interactions.machines_changed()
    assert shell.interactions.current.id == "b" and second.replies == []
    shell.interactions.supersede("b")

    router.away_at = ""
    shell.interactions.machines_changed()
    shell.interactions.open_current()
    await _until(lambda: "› ✗  Deny" in _screen(shell), "the dialog again")
    shell.app.inject({"key": "enter"})
    await _until(lambda: router.replies, "the reply")


async def test_f2_right_after_the_item_changed_is_not_taken_for_it(shell, monkeypatch):
    monkeypatch.setattr(mod, "SETTLE_SECONDS", 0.2)
    _ask(shell, "a")
    shell.interactions.open_current()
    assert shell.interactions._open is None
    await asyncio.sleep(0.25)
    shell.interactions.open_current()
    assert shell.interactions._open is not None


async def test_next_walks_the_queue_and_closes_the_dialog(shell):
    _ask(shell, "a")
    _ask(shell, "b")
    shell.interactions.open_current()
    await _until(lambda: "› ✗  Deny" in _screen(shell), "the dialog")
    shell.interactions.next()
    await _until(lambda: "2 of 2" in _screen(shell), "the second one")
    await _until(lambda: "✗  Deny" not in _screen(shell), "the dialog is closed")
    shell.interactions.next()
    assert shell.interactions.current.id == "a"


async def test_what_follows_can_be_answered(shell):
    """Not one whose machine is away; from the Work page it is shown there."""
    routers = [_ask(shell, name) for name in "abc"]
    routers[1].away_at = "desk"
    shell.reading = "ask:a"
    shell.interactions.open_current()
    await _until(lambda: "› ✗  Deny" in _screen(shell), "the dialog")
    shell.app.inject({"key": "enter"})
    await _until(lambda: "Allow c? · 3 of 3" in _screen(shell), "the third")
    assert shell.chosen == "ask:c" and routers[2].replies == []


async def test_one_settled_by_the_answer_before_it_makes_way_for_the_next(shell):
    routers = [_ask(shell, name) for name in "abc"]
    shell.interactions.open_current()
    await _until(lambda: "› ✗  Deny" in _screen(shell), "the dialog")
    shell.app.inject({"key": "enter"})
    await _until(lambda: "Allow b? · 2 of 3" in _screen(shell), "the second")
    shell.interactions.answered("b", "allow", {LET_THROUGH: True})
    await _until(lambda: "Allow c? · 2 of 2" in _screen(shell), "the third")
    # one that is settled from elsewhere gives the keys back
    _ask(shell, "d")
    shell.interactions.supersede("c")
    await _until(lambda: "│ > " in _screen(shell), "the input box back")
    assert [len(router.replies) for router in routers] == [1, 0, 0]


async def test_a_long_one_says_what_is_hidden_and_shows_all_of_it(shell):
    detail = "\n".join(f"step {i}" for i in range(60))
    router = _ask(shell, "a", detail=detail)
    await _until(lambda: "… 55 more lines" in _screen(shell), "the count")
    shell.interactions.open_current()
    await _until(lambda: "Show all of it" in _screen(shell), "the row")
    shell.app.inject(*[{"key": "down"}] * 3, {"key": "enter"})
    await _until(lambda: shell.view.rendered, "the whole text")
    kind, title, body, _ = shell.view.rendered[0]
    assert (kind, title) == ("markdown_notice", "Allow a?") and "step 59" in body
    # still open, back on the declining answer
    await _until(lambda: "› ✗  Deny" in _screen(shell), "the dialog again")
    assert router.replies == []


async def test_full_screen_shows_a_long_one_whole_on_the_work_page(shell):
    shell.mode = "fullscreen"
    router = _ask(shell, "a", detail="\n".join(f"step {i}" for i in range(60)))
    await _until(lambda: "more lines" in _screen(shell), "the notice")
    shell.interactions.open_current()
    await _until(lambda: "Show all of it" in _screen(shell), "the row")
    shell.app.inject(*[{"key": "down"}] * 3, {"key": "enter"})
    await _until(lambda: shell.chosen == "ask:a", "the page")
    assert not shell.view.rendered and router.replies == [], "nothing answered"
    # shown there, it is not announced a second time
    shell.reading = "ask:a"
    shell.interactions.redraw()
    await _until(lambda: "Allow a?" not in _screen(shell), "no notice")
    shell.interactions.open_current()
    await _until(lambda: "› ✗  Deny" in _screen(shell), "answered from there")
    assert "Show all of it" not in _screen(shell)
    shell.app.inject({"key": "esc"})


async def test_a_timeout_removes_it_and_a_late_reply_says_so(shell):
    _ask(shell, "a", timeout_s=0.05)
    await _until(lambda: shell.interactions.count == 0, "the timeout")
    assert shell.view.rendered[0][1] == "Allow a? · timed out"
    router = _ask(shell, "b", router=_Router(accept=False))
    shell.interactions.open_current()
    await _until(lambda: "› ✗  Deny" in _screen(shell), "the dialog")
    shell.app.inject({"key": "enter"})
    await _until(lambda: "too late (superseded)" in _screen(shell), "the notice")
    assert router.replies


async def test_a_text_that_was_not_taken_is_not_lost(shell):
    _ask_text(shell, "a", router=_Router(accept=False))
    await _type_answer(shell, "eu-west", "› eu-west")
    shell.app.inject({"key": "enter"})
    unsent = ("notice", "not sent: eu-west", "warning", None)
    await _until(lambda: unsent in shell.view.rendered, "the text in the chat")
    await _until(lambda: "enter submit" not in _screen(shell), "the dialog closed")

    away = _ask_text(shell, "b")
    await _type_answer(shell, "us-east", "› us-east")
    away.away_at = "desk"
    shell.app.inject({"key": "enter"})
    await _until(lambda: "answer once desk is back" in _screen(shell), "the notice")
    away.away_at = ""
    shell.interactions.open_current()
    await _until(lambda: "› us-east" in _screen(shell), "the text again")
    shell.app.inject({"key": "enter"})
    await _until(lambda: away.replies, "the reply")
    assert away.replies[0].values == {"text": "us-east"}
    assert shell.view.rendered == [unsent]


@pytest.mark.skipif(not REPORTS_DRAFT, reason="this KohakuTUI reports no typed text")
async def test_what_is_typed_outlives_the_dialog(shell):
    router = _ask_text(shell, "a", default="eu")
    _ask_text(shell, "b")
    await _type_answer(shell, "-west", "› eu-west")
    shell.app.inject({"key": "esc"})
    await _until(lambda: "enter submit" not in _screen(shell), "put off")
    await _type_answer(shell, "-1", "› eu-west-1")
    # to the other one and back
    shell.interactions.next()
    await _until(lambda: "enter submit" not in _screen(shell), "closed")
    shell.interactions.next()
    await _type_answer(shell, "a", "› eu-west-1a")
    assert shell.view.rendered == [] and router.replies == []

    shell.interactions.supersede("a")
    assert shell.view.rendered == [
        ("notice", "Which bucket for a? · answered elsewhere", "muted", None),
        ("notice", "not sent: eu-west-1a", "warning", None),
    ]
    # nothing was typed for the other one, so nothing is said when it goes
    shell.interactions.supersede("b")
    assert [row[1] for row in shell.view.rendered][2:] == [
        "Which bucket for b? · answered elsewhere"
    ]


async def test_a_question_of_its_own_waits_like_the_others(shell):
    asked = asyncio.create_task(
        shell.interactions.ask("Which?", [{"id": "x", "label": "X"}])
    )
    await _until(lambda: "Which?" in _screen(shell), "the notice")
    shell.app.inject({"text": "1"}, {"key": "enter"})
    await asyncio.sleep(0.1)
    assert not asked.done()
    shell.interactions.open_current()
    await _until(lambda: "› X" in _screen(shell), "the list")
    shell.app.inject({"key": "enter"})
    assert await asyncio.wait_for(asked, 5) == "x"

    gone = asyncio.create_task(shell.interactions.ask("Again?", []))
    await _until(lambda: shell.interactions.count == 1, "the second question")
    gone.cancel()
    await _until(lambda: shell.interactions.count == 0, "withdrawn")


async def test_close_leaves_nothing_behind(shell):
    router = _ask(shell, "a", timeout_s=60)
    shell.interactions.open_current()
    await _until(lambda: "› ✗  Deny" in _screen(shell), "the dialog")
    shell.interactions.close()
    await _until(lambda: "Allow a?" not in _screen(shell), "the notice gone")
    assert router.replies == [] and not shell.interactions._timers


async def test_a_sub_agents_question_is_whole_in_an_80_column_full_screen(monkeypatch):
    monkeypatch.setattr(
        mod.shutil, "get_terminal_size", lambda *_, **__: os.terminal_size((80, 24))
    )
    monkeypatch.setattr(mod, "SETTLE_SECONDS", 0.0)
    # as wide as the chat is there, beside the rail
    app = App(backend="test", size=(56, 24), interrupt="event")
    app.start()
    try:
        shell = _Shell(app)
        shell.mode, shell.beside_chat = "fullscreen", lambda columns: 24
        prompt = "Allow tool: write? (sub-agent worker)"
        path = "path: C:/work/service/src/limiter/window.py"
        options = [
            {"id": "allow_session", "label": "Always allow"},
            {"id": "deny", "label": "Deny"},
        ]
        payload = {"prompt": prompt, "detail": path, "options": options}
        event = OutputEvent(type="confirm", interactive=True, id="q", payload=payload)
        shell.interactions.add(event, _Router(), shell.view)
        await _until(lambda: prompt in _screen(shell), "the question")
        screen = _screen(shell)
        assert path in screen and "more line" not in screen
        shell.interactions.open_current()
        await _until(lambda: "Always allow" in _screen(shell), "the answers")
        assert _screen(shell).count(prompt) == 2
    finally:
        shell.interactions.close()
        app.stop()
