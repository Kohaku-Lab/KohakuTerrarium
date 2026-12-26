"""What of a session is worth a notification: one table over the states of its turn."""

import json
from datetime import datetime, timezone

import pytest

from kohakuterrarium.api.push.devices import PushDevice
from kohakuterrarium.api.push.items import given_items, read_items, told_items
from kohakuterrarium.api.push.notices import opening

ASKED, LATER = "2026-01-01T10:00:00+00:00", "2026-01-01T10:05:00+00:00"
BEFORE = "2026-01-01T09:00:00+00:00"


def _row(**given) -> dict:
    row = {"id": "s", "runtime_id": "g", "saved_name": "saved", "is_live": True}
    return {**row, "title": "Shed", "turn": None, **given}


def _device(words: dict, **wants) -> PushDevice:
    return PushDevice(
        id="d", name="", endpoint="https://push.example/d", p256dh="", auth="", key="",
        user=None, proof={}, words=words, wants=wants, since=0, renewed=0,
    )  # fmt: skip


def _turn(state: str, ended: str = LATER, **more) -> dict:
    return {"state": state, "ended_at": ended, "creature": "ann", **more}


@pytest.mark.parametrize(
    "turn, asked, before, how",
    [
        (_turn("completed"), ASKED, "", "completed"),
        (_turn("failed"), ASKED, "", "failed"),
        # It runs, waits, or was never asked for by a person.
        (_turn("running", ""), ASKED, "", "running"),
        (_turn("waiting", ""), ASKED, "", None),
        (_turn("completed"), None, "", None),
        # The end is that of an older turn; the new one has only just begun.
        (_turn("completed", BEFORE), ASKED, "", None),
        # A restart of KT cut it off: it goes on, and who asked is known from before.
        (_turn("interrupted", cut_off=True), None, ASKED, None),
        (_turn("completed"), None, ASKED, "completed"),
    ],
)
def test_the_end_of_a_turn_that_a_person_asked_for(turn, asked, before, how):
    read = read_items(
        [_row(turn=turn, asked_at=asked)], {"s": before} if before else {}
    )
    assert [item.how for item in read.items.values()] == ([how] if how else [])
    # What a person asked for stays known until that turn has ended.
    assert read.asked == ({"s": asked or before} if asked or before else {})


@pytest.mark.parametrize(
    "who, asked_later, state, asks",
    [
        # The turn put a question to the user and rests: the question says it all.
        ("ann", 290, "completed", {"waits": False, "ended": True}),
        # The question is of an earlier turn, so that the end of this one is news.
        ("ann", -5, "completed", {"waits": False, "ended": False}),
        # She asked and went on with her work, or somebody else asks: the result is news.
        ("ann", 60, "completed", {"waits": False, "ended": False}),
        ("bob", 290, "completed", {"waits": False, "ended": False}),
        ("ann", 290, "running", {"waits": False, "works": False}),
    ],
)
def test_a_turn_that_ended_with_a_question_is_told_by_it(who, asked_later, state, asks):
    at = datetime.fromisoformat(ASKED).timestamp() + asked_later
    question = {"id": "q", "creature": who, "wait": False, "asked_at": at}
    read = read_items(
        [_row(turn=_turn(state), asked_at=ASKED, questions=[question])], {}
    )
    assert {item.kind: item.asks for item in read.items.values()} == asks
    assert read.asked == {"s": ASKED}


def test_everything_that_waits_is_told_once_and_rows_that_were_not_read_are_unclear():
    held = {"id": "q1", "creature": "ann", "wait": True, "text": "Which?"}
    waiting = _row(
        turn=_turn("waiting", ""),
        waiting=["ann"],
        asks=[{"id": "q1", "creature": "ann", "text": "Which?", "tool": "bash"}],
        questions=[held, {"id": "q2", "creature": "ann", "wait": False}],
        stopped_drives=[
            {"creature": "ann", "drive_id": "d", "at": LATER, "title": "Go"}
        ],
    )
    dormant = _row(id="t", is_live=False, questions=[{"id": "q3", "creature": "bo"}])
    asked = {"id": "q4", "creature": "cat", "wait": True, "away_at": "desk"}
    away = _row(id="a", is_live=False, is_away=True, questions=[asked])
    read = read_items([waiting, dormant, away, _row(id="u")], {"t": ASKED})
    assert set(read.items) == {"q1", "q2", f"drive:d@{LATER}", "q3", "q4"}
    assert read.unclear == {"u"} and read.asked == {"t": ASKED}


def test_what_one_restart_cut_off_is_one_notification_for_all_sessions():
    def told(rows, words):
        ((_, item),) = read_items(rows, {}).items.items()
        return json.loads(opening(item, _device(words)))

    cut = {"id": "cut_off:b1", "creatures": ["ann", "bob"], "at": 1.0}
    rows = [_row(id=name, cut_off=[cut]) for name in "stu"]
    words = {"cutOffBody": "{target} was cut off", "cutOffMany": "{n} were cut off"}
    about = told(rows, words)
    assert (about["id"], about["body"]) == ("cut_off:b1", "3 were cut off")
    body = told(rows[:1], words)["body"]
    assert "ann, bob" in body and body.endswith("was cut off")
    crash = [_row(id=name, cut_off=[{**cut, "crashed": True}]) for name in "st"]
    crashed = {**words, "crashedBody": "{target} ended", "crashedMany": "{n} ended"}
    assert told(crash, crashed)["body"] == "2 ended"
    assert told(crash[:1], crashed)["body"].endswith("bob ended")
    gone = [_row(id="s", cut_off=[{**cut, "unexpected": True}])]
    ended = {**crashed, "endedBody": "{target}: KT ended"}
    assert told(gone, ended)["body"].endswith("bob: KT ended")
    # A device that signed up before these words were there is told all the same.
    assert told(rows[:1], {"waitingBody": "{target} waits"})["body"].endswith("waits")


def test_two_compared_generations_of_one_creature_are_told_apart():
    made = {"id": "0001", "at": ASKED, "by": "keeper", "why": "Rather\n a fish"}
    clock = datetime.fromisoformat(ASKED).astimezone().strftime("%H:%M")
    rows = [
        _row(
            id=id,
            title="tea-friend",
            called={"ann": "tea-friend"},
            generation={**made, "now": now, "why": why},
            questions=[{"id": id, "creature": "ann", "text": "Which?"}],
        )
        for id, now, why in (
            ("a", True, made["why"]),
            ("b", False, made["why"]),
            ("c", False, ""),
        )
    ]
    words = {"waitingBody": "{target}", "now": "Now"}
    told = [
        json.loads(opening(item, _device(words)))["body"]
        for item in read_items(rows, {}).items.values()
    ]
    assert told == [
        "tea-friend · Now · Rather a fish",
        f"tea-friend · {clock} · Rather a fish",
        f"tea-friend · {clock}",
    ]


def _gem(*results: tuple[str, float]) -> list[dict]:
    ringing = [{"id": id, "at": 1.0, "ring_at": at, "text": id} for id, at in results]
    return [{"id": "g", "name": "Ruby", "ringing": ringing}]


@pytest.mark.parametrize(
    "later, told, more",
    [
        # Nobody opened it, or somebody opened the later one of the two.
        ([("r2", 20.0), ("r1", 20.0)], "r2", 1),
        ([("r1", 20.0)], None, 0),
        # An older result that waited for the evening rings now.
        ([("r2", 20.0), ("r1", 30.0)], "r1", 1),
        ([("r3", 40.0)], "r3", 0),
        ([], None, 0),
    ],
)
def test_a_gems_tells_its_result_that_rang_last_once(later, told, more):
    _, asked = told_items(_gem(("r2", 20.0), ("r1", 20.0)), {})
    items, asked = told_items(_gem(*later), asked)
    assert [(item.text, item.more) for item in items.values()] == (
        [(told, more)] if told else []
    )
    # What rang once is remembered, also after everything was opened.
    assert asked


@pytest.mark.parametrize("preview", [True, False])
def test_an_approval_names_the_tool_and_words_are_no_place_holders(preview):
    row = _row(
        title="{tool} Shed",
        turn=_turn("waiting", ""),
        waiting=["ann"],
        asks=[{"id": "q", "creature": "ann", "tool": "bash", "text": "rm -rf secret"}],
    )
    (item,) = read_items([row], {}).items.values()
    words = {
        "waitingTitle": "Waits",
        "waitingBody": "{target}",
        "waitingBodySummary": "{target}: {summary}",
        "allowTool": "Allow {tool}?",
    }
    text = opening(item, _device(words, preview=preview)).decode()
    assert "secret" not in text and "{tool} Shed · ann" in text
    assert ("Allow bash?" in text) is preview


@pytest.mark.parametrize(
    "more, place",
    [
        ({"kind": "session"}, ["history", "shed 100%"]),
        # The page takes the parts of a Pearl's address apart itself.
        (
            {"kind": "pearl", "creature": "a/b", "pearl": "p"},
            ["pearl", "shed%20100%25", "a%2Fb", "p"],
        ),
    ],
)
def test_a_copy_is_told_until_it_is_seen_and_leads_to_itself(more, place):
    row = {"id": "1", "session": "shed 100%", "title": "Shed", "by": "ann"}
    row |= {"at": ASKED, "seen": False, **more}
    assert given_items([row | {"seen": True}]) == {}
    (item,) = given_items([row]).values()
    assert datetime.fromtimestamp(item.since, timezone.utc).isoformat() == ASKED
    for words, title in (
        ({"givenSession": "{name}!", "givenPearl": "{name}!"}, "ann!"),
        # A page of before gave no words for it.
        ({}, "ann"),
    ):
        message = json.loads(opening(item, _device(words)))
        assert (message["title"], message["body"]) == (title, "Shed")
        assert (message["place"], message["asks"]) == (place, "")


def test_a_notification_says_the_words_of_an_answer_without_its_marks():
    row = _row(title="", preview="Plan **the** line", turn=_turn("completed"))
    (item,) = read_items([row], {"s": ASKED}).items.values()
    words = {"completedTitle": "Done", "completedBodySummary": "{target}: {summary}"}
    answer = "## Plan\n\n| Line | Stops |\n|---|---|\n| **North** | 6 |"
    text = opening(item, _device(words, preview=True), answer).decode()
    assert "Plan the line · ann: Plan Line Stops North 6" in text


def _asked(**given) -> dict:
    one = {"id": "q_0a1b2c-1", "creature": "ann", "text": "Which colour?", **given}
    row = _row(questions=[one])
    (item,) = read_items([row], {}).items.values()
    return item


def _message(item, **wants) -> dict:
    device = _device({"allowTool": "Allow {tool}?"}, answers=True, **wants)
    packed = opening(item, device)
    # What a push service takes, less the seal.
    assert len(packed) <= 3993
    return json.loads(packed)


def test_a_question_comes_with_its_options_and_where_the_answer_goes():
    long = [{"id": str(n), "label": "\u8272" * 80} for n in range(1, 31)]
    item = _asked(text="\u8272" * 400, choices=long)
    message = _message(item, preview=True)
    options, ask = message["ask"]["options"], message["ask"]
    assert ask["to"] == "api/sessions/saved/questions/q_0a1b2c-1/answer"
    assert ask["more"] and 5 < len(options) < 30 and options[0][0] == "1"
    few = _message(_asked(choices=[{"id": "1", "label": "Blue"}]), preview=True)
    assert few["ask"]["options"] == [["1", "Blue"]] and "more" not in few["ask"]
    # A device that shows no words cannot offer them as buttons.
    assert "says" not in _message(item) and "ask" not in _message(item)
    # A browser gets the message it knows.
    assert "ask" not in json.loads(opening(item, _device({}, preview=True)))


@pytest.mark.parametrize("given", [{"tool": "bash"}, {}])
def test_what_is_decided_in_kt_has_no_answer_on_a_notification(given):
    assert "ask" not in _message(_asked(**given), preview=True)


def test_the_end_of_a_turn_takes_the_place_of_that_it_runs():
    def told(turn):
        row = _row(turn=turn, asked_at=ASKED)
        (item,) = read_items([row], {}).items.values()
        return item, _message(item)

    (runs, before), (ended, after) = told(_turn("running", "")), told(
        _turn("completed")
    )
    assert runs.id != ended.id and before["tag"] == after["tag"]
    assert before["at"] == datetime.fromisoformat(ASKED).timestamp()
