"""``studio/chat/conversation.py``."""

import pytest

from kohakuterrarium.studio.chat.conversation import (
    Conversation,
    HasRead,
    Said,
    TurnOver,
    growing_text,
    pictures_of,
    shown_text,
    user_words,
)


def _events(*rows):
    events = []
    for number, (kind, more) in enumerate(rows, 1):
        events.append({"type": kind, "event_id": number, "ts": float(number), **more})
    return events


def _round(text, call=False):
    rows = [("assistant_round_start", {}), ("text_chunk", {"content": text[:2]})]
    rows.append(("text_chunk", {"content": text[2:]}))
    rows += [("tool_call", {"name": "x"})] if call else []
    return [*rows, ("assistant_message", {"message": {"content": "raw [/x]"}})]


def _user(text, key=""):
    return ("user_input", {"content": text, "pending_id": key})


WAKE = (
    "inbound_message",
    {"event_type": "timer", "notice": {"activity": "trigger_fired"}},
)
# How sessions of earlier versions store what comes from elsewhere.
OLD_WAKE = ("trigger_fired", {"trigger_id": "gem"})
OLD_MESSAGE = ("activity:wire_inbound", {"from": "scout"})
START, END = ("processing_start", {}), ("processing_end", {})
ERROR = ("processing_error", {"error": "away"})


def _texts(found):
    return [f.text for f in found if isinstance(f, Said)]


def test_a_turn_with_the_user():
    rows = [_user("hi", "k"), START, *_round("I look.", True), *_round("Done."), END]
    said = Conversation().read(_events(*rows))
    assert said[0] == Said(1, "hi", by_user=True, key="k")
    assert said[1] == HasRead(3)
    assert [(s.text, s.quiet) for s in said[2:4]] == [
        ("I look.", True),
        ("Done.", False),
    ]
    assert said[4:] == [TurnOver(len(rows), failed=False)]


def _done(*jobs):
    return ("activity:background_result", {"jobs": [{"job_id": job} for job in jobs]})


@pytest.mark.parametrize(
    "opened_by",
    [
        [WAKE],
        [OLD_WAKE],
        [OLD_MESSAGE],
        [("inbound_message", {"event_type": "creature_output", "from": "scout"})],
        [("inbound_message", {"event_type": "channel_message", "channel": "x"})],
        [("inbound_message", {"event_type": "drive_wake"})],
        [_done("of_nobody")],
        [("something_new", {})],
        [],
    ],
)
def test_what_the_user_did_not_open_is_its_own(opened_by):
    talk = [_user("hi"), START, *_round("Hello."), END]
    own = [*opened_by, START, *_round("I look.", True), *_round("Private."), END]
    after = [_user("so?"), START, *_round("All is well."), END]
    found = Conversation().read(_events(*talk, *own, *after))
    assert _texts(found) == ["hi", "Hello.", "so?", "All is well."]
    assert [f.with_user for f in found if isinstance(f, TurnOver)] == [
        True,
        False,
        True,
    ]


def test_a_wake_in_the_middle_of_an_answer():
    rows = [_user("hi"), START, *_round("I look.", True), WAKE, *_round("Found."), END]
    assert _texts(Conversation().read(_events(*rows)))[-1] == "Found."
    late = [_user("hi"), START, *_round("Found."), WAKE, *_round("Private."), END]
    assert _texts(Conversation().read(_events(*late))) == ["hi", "Found."]


def test_a_wake_is_its_own_until_the_user_joins():
    joined = [
        WAKE,
        START,
        *_round("Hm.", True),
        ("user_input_injected", {"content": "x"}),
    ]
    joined += [*_round("Yes."), END]
    assert _texts(Conversation().read(_events(*joined))) == ["x", "Yes."]


def test_the_report_of_background_work_goes_to_the_user():
    mine = ("tool_call", {"name": "bash", "call_id": "bash_1"})
    own = ("subagent_call", {"name": "explore", "job_id": "agent_2"})
    rows = [_user("go"), START, mine, *_round("Started."), END]
    rows += [WAKE, START, own, *_round("Private."), END]
    rows += [_done("bash_1"), START, *_round("It is ready."), END]
    rows += [_user("ok"), START, *_round("Good."), END]
    rows += [_done("agent_2"), START, *_round("Private too."), END]
    said = _texts(Conversation().read(_events(*rows)))
    assert said == ["go", "Started.", "It is ready.", "ok", "Good."]


def test_which_turns_have_failed():
    failed = [_user("a"), START, ("assistant_round_start", {}), ERROR, END]
    after_tool = [_user("a"), START, *_round("I look.", True), ERROR, END]
    recovered = [_user("a"), START, ERROR, *_round("Done."), END]
    answered = [_user("a"), START, *_round("Done."), ERROR, END]
    for rows, expected in (
        (failed, True),
        (after_tool, True),
        (recovered, False),
        (answered, False),
    ):
        assert Conversation().read(_events(*rows))[-1].failed is expected


def test_it_goes_on_in_the_middle_of_a_round():
    rows = _events(_user("hi"), START, *_round("Hello there."), END)
    reader, found = Conversation(), []
    for event in rows:
        found += reader.read([event])
        if event is not rows[-1]:
            assert reader.settled == {}, "nothing is whole before the turn ends"
    assert _texts(found) == ["hi", "Hello there."]
    assert reader.settled == {"event": len(rows), "ts": float(len(rows))}


def test_what_an_interrupted_round_had_is_not_sent():
    rows = [_user("a"), START, *_round("part")[:2], END, _user("b"), START]
    rows += [*_round("Whole."), END]
    assert _texts(Conversation().read(_events(*rows))) == ["a", "b", "Whole."]


def test_a_turn_that_was_stopped():
    stop = ("activity:interrupt", {})
    before = [_user("a"), START, *_round("part")[:2], stop, END]
    after = [_user("a"), START, *_round("Done."), stop, END]
    both = [_user("a"), START, ERROR, stop, END]
    for rows, expected in ((before, True), (after, False), (both, True)):
        over = Conversation().read(_events(*rows))[-1]
        assert (over.stopped, over.failed) == (expected, False)


def test_words_of_the_user_with_attachments():
    content = [
        {"type": "text", "text": "see"},
        {"type": "file", "file": {"name": "a.txt"}},
        {"type": "image_url", "image_url": {}, "meta": {"source_name": "p.png"}},
        {"type": "image_url", "image_url": {}},
    ]
    assert (
        user_words(content)
        == "see\n[file: a.txt]\n[picture: p.png]\n[picture: picture]"
    )
    assert user_words(None) == ""


def test_blocks_that_only_kt_draws():
    text = 'Before\n<ui>\n<button id="a">Go</button>\n</ui>\nAfter'
    assert shown_text(text) == "Before\n[→ KT]\nAfter"
    assert shown_text("```\n<ui>\n```") == "```\n<ui>\n```"


def _tool(*paths):
    artifacts = [{"relative_path": p, "url": f"/a/{p}"} for p in paths]
    return ("tool_result", {"tool_metadata": {"artifacts": artifacts}})


def test_pictures_go_with_the_answer():
    made = _tool("generated_images/1/cat.png", "tool_outputs/screen.png")
    video = _tool("generated_videos/a.mp4")
    own = ("assistant_image", {"url": "/a/own.png"})
    link = "Done ![the cat](/a/generated_images/1/cat.png)."
    rows = [
        _user("a cat"),
        START,
        *_round("I draw.", True),
        made,
        *_round("Longer.", True),
        video,
        own,
        *_round(link),
        END,
    ]
    said = [s for s in Conversation().read(_events(*rows)) if isinstance(s, Said)]
    assert [s.files for s in said[:3]] == [(), (), ()], "what comes first is only words"
    assert said[3].text == "Done [the cat]."
    assert said[3].files == (
        "/a/generated_images/1/cat.png",
        "/a/generated_videos/a.mp4",
        "/a/own.png",
    )


def test_pictures_without_a_word_and_in_an_own_wake():
    made = _tool("generated_images/cat.png")
    rows = [_user("a cat"), START, *_round("", True), made, END]
    said = [s for s in Conversation().read(_events(*rows)) if isinstance(s, Said)]
    assert (said[1].text, said[1].files) == ("", ("/a/generated_images/cat.png",))
    rows = [WAKE, START, *_round("", True), made, END, _user("hi"), *_round("Yes"), END]
    said = [s for s in Conversation().read(_events(*rows)) if isinstance(s, Said)]
    assert [(s.text, s.files) for s in said] == [("hi", ()), ("Yes", ())]


def test_the_answer_after_a_money_limit_goes_to_who_asked():
    parts = {"code": "cost_reached_team", "limit": "1.50", "more": "2.00", "used": "2"}
    stop = ("processing_error", {"error": "limit", "stop_parts": parts})
    notice = {"activity": "trigger_fired", "trigger_id": "more_allowed"}
    more = ("inbound_message", {"event_type": "timer", "notice": notice})
    reader = Conversation()
    events = _events(_user("hi", "k"), START, stop, END, WAKE, START, stop, END)
    ends = [one for one in reader.read(events) if isinstance(one, TurnOver)]
    assert ends[0] == TurnOver(4, failed=True, money={"limit": "1.50", "more": "2.00"})
    found = reader.read(_events(more, START, *_round("Here."), END))
    assert _texts(found) == ["Here."] and found[-1].with_user
    # The next allowance is for the creature's own work.
    own = reader.read(_events(WAKE, START, stop, END, more, *_round("Mine."), END))
    assert _texts(own) == []


def test_pictures_in_a_text():
    text = '![a](C:/my pics/a.png "t") ![](<b.png>) ![web](https://x.y/c.png) [d](e)'
    left, files = pictures_of(text)
    assert left == "[a]  ![web](https://x.y/c.png) [d](e)"
    assert files == ["C:/my pics/a.png", "b.png"]


def _carried(*rows):
    return [(kind, {**more, "carried": True}) for kind, more in rows]


def test_what_a_new_branch_repeats_was_said_before():
    """A retry of a turn with two answers says only what is new in it."""
    picture = ("assistant_image", {"url": "/a/generated_images/x.png"})
    joined = ("user_input_injected", {"content": "and this"})
    first = [START, *_round("Early."), picture, joined, *_round("So."), END]
    rows = [_user("hi"), *first, WAKE, START, *_round("Private."), END]
    reader = Conversation()
    assert _texts(reader.read(_events(*rows)))[:3] == ["hi", "Early.", "and this"]
    again = [_user("hi"), *_carried(*first, WAKE), START, *_round("Again."), END]
    found = reader.read(_events(*again))
    assert _texts(found) == ["hi"]
    assert [f.with_user for f in found if isinstance(f, TurnOver)] == [False]


def test_the_new_answer_to_a_message_that_joined_goes_to_the_user():
    joined = ("user_input_injected", {"content": "and this", "pending_id": "k"})
    rows = [_user("hi"), *_carried(joined), START, *_round("Again."), END]
    assert _texts(Conversation().read(_events(*rows))) == ["hi", "Again."]


GROWING = [
    "See [the docs](https://x.org/a_(b)) and ![a cat](cat.png) there.\n\nDone [x].",
    "Wave [sticker: Wave] back.\n- [ ] one\n- [x] two",
    "First\n\n<ui>\n<callout>Look</callout>\n</ui>\n\nthen 3 < 4 and a <b>word</b>.",
    'Before\n<callout>one</callout>\n<stat label="a" value="1"/>\nafter it',
    "Words <ui><callout>late</callout></ui> go on.",
    "```html\n<ui>\n  a[0] = [1\n</ui>\n```\nEnd.",
]


@pytest.mark.parametrize("text", GROWING)
def test_what_is_shown_of_an_answer_stays_its_beginning(text):
    """An app cannot take back what people have seen of an answer."""

    def shown(words):
        return pictures_of(words)[0].rstrip()

    whole = shown(shown_text(text))
    seen = [shown(growing_text(text[:end])) for end in range(len(text) + 1)]
    assert [part for part in seen if not whole.startswith(part)] == []
    assert seen[-1] == whole and len(set(seen)) > len(whole) / 3, "it does grow"


def test_an_answer_that_is_being_written():
    """Only for the user, in every round, and never beside a call."""
    talk = Conversation()
    assert talk.written("I look around.") == ""
    talk.read(_events(_user("hi"), *_round("One moment.", call=True)))
    assert talk.written("Here it") == "Here it"
    talk.read(_events(("assistant_round_start", {}), ("text_chunk", {"content": "He"})))
    assert talk.written("re it is") == "Here it is"
    talk.read(_events(("tool_call", {"name": "x"})))
    assert talk.written("more") == ""
    talk.read(_events(("processing_end", {})))
    assert talk.written("Now for me") == ""
