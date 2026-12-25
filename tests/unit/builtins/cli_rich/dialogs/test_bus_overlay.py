"""A question in the inline terminal: all of it can be read, and it stays until answered."""

import re

import pytest

from kohakuterrarium.builtins.cli_rich.dialogs.bus_overlay import BusInteractiveOverlay
from kohakuterrarium.modules.output.event import OutputEvent

ANSI = re.compile(r"\x1b\[[0-9;]*m")


class Router:
    def __init__(self):
        self.replies = []
        self.answers = {}

    def submit_reply_with_status(self, reply):
        self.replies.append(reply.action_id)
        return self.answers.get(reply.action_id, (True, "accepted"))


def _question(detail, event_id="e1"):
    return OutputEvent(
        type="confirm",
        id=event_id,
        interactive=True,
        payload={
            "prompt": "Allow tool: bash?",
            "detail": detail,
            "options": [{"id": "allow_once", "label": "Allow once"}],
        },
    )


def _open(detail):
    router = Router()
    overlay = BusInteractiveOverlay(lambda: router)
    overlay.open(_question(detail))
    return overlay, router


def _text(overlay, height=30):
    return ANSI.sub("", overlay.render(80, height))


def test_a_detail_that_fits_is_printed_whole_without_a_position():
    overlay, _ = _open("one\ntwo")
    shown = _text(overlay)
    assert "one" in shown and "two" in shown
    assert "PgUp" not in shown


def test_paging_reaches_every_line_and_the_options_stay_visible():
    overlay, router = _open("\n".join(f"step-{i:03d}" for i in range(100)))
    seen = set()
    for _ in range(20):
        shown = _text(overlay)
        assert len(shown.splitlines()) <= 30
        assert "Allow once" in shown
        seen |= set(re.findall(r"step-\d+", shown))
        assert overlay.handle_key("pagedown")
    assert len(seen) == 100
    assert "of 100" in shown
    for _ in range(20):
        overlay.handle_key("pageup")
    assert "step-000" in _text(overlay)
    assert router.replies == []


def test_one_long_command_is_wrapped_not_cut():
    command = "x" * 700 + "END"
    overlay, _ = _open(command)
    pages = ""
    for _ in range(10):
        pages += _text(overlay)
        overlay.handle_key("pagedown")
    assert "END" in pages
    assert "…" not in pages


def test_the_next_prompt_starts_at_its_first_line():
    overlay, _ = _open("\n".join(f"a-{i}" for i in range(90)))
    overlay.open(_question("\n".join(f"b-{i}" for i in range(90)), "e2"))
    overlay.handle_key("pagedown")
    _text(overlay)
    overlay.handle_key("enter")
    assert "b-0 " in _text(overlay)


@pytest.mark.parametrize(
    "answer, open_still",
    [((True, "accepted"), False), (True, False), ((False, "unknown"), True)],
)
def test_a_question_is_asked_once_and_stays_until_its_answer_is_taken(
    answer, open_still
):
    overlay, router = _open("one")
    router.answers = {"allow_once": answer}
    overlay.open(_question("one"))
    overlay.handle_key("enter")
    assert router.replies == ["allow_once"]
    assert overlay.visible is open_still
    assert overlay.pending_event_ids == ({"e1"} if open_still else set())


def test_whether_a_tool_may_run_is_asked_in_the_language_of_the_user(monkeypatch):
    monkeypatch.setenv("LC_ALL", "zh_TW.UTF-8")
    ids = ("allow_once", "allow_session", "deny", "never_ask")
    overlay = BusInteractiveOverlay(Router)
    payload = {"prompt": "Allow tool: bash?", "tool": "bash", "always": "bash"}
    payload["options"] = [{"id": one, "label": f"english {one}"} for one in ids]
    overlay.open(OutputEvent("confirm", id="e1", interactive=True, payload=payload))
    shown = _text(overlay)
    assert "允許它" in shown
    assert "Allow" not in shown and "english" not in shown
