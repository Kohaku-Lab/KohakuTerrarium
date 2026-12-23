"""``studio/chat/conversation.py``."""

from kohakuterrarium.studio.chat.conversation import (
    Conversation,
    Said,
    TurnOver,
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


WAKE = ("trigger_fired", {"trigger_id": "gem"})
START, END = ("processing_start", {}), ("processing_end", {})
ERROR = ("processing_error", {"error": "away"})


def _texts(found):
    return [f.text for f in found if isinstance(f, Said)]


def test_a_turn_with_the_user():
    rows = [_user("hi", "k"), START, *_round("I look.", True), *_round("Done."), END]
    said = Conversation().read(_events(*rows))
    assert said[0] == Said(1, "hi", by_user=True, key="k")
    assert [(s.text, s.quiet) for s in said[1:3]] == [
        ("I look.", True),
        ("Done.", False),
    ]
    assert said[3] == TurnOver(len(rows), failed=False)


def test_a_wake_is_its_own_until_the_user_joins():
    wake = [WAKE, START, *_round("Nothing to do."), END]
    reader = Conversation(to_user=True)
    assert _texts(reader.read(_events(*wake))) == []
    assert reader.settled["to_user"] is False
    joined = [
        WAKE,
        START,
        *_round("Hm.", True),
        ("user_input_injected", {"content": "x"}),
    ]
    joined += [*_round("Yes."), END]
    assert _texts(Conversation().read(_events(*joined))) == ["x", "Yes."]


def test_the_report_of_background_work_goes_to_the_user():
    rows = [_user("go"), START, *_round("Started."), END]
    later = [START, *_round("It is ready."), END]
    assert _texts(Conversation().read(_events(*rows, *later)))[-1] == "It is ready."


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
    assert reader.settled == {
        "event": len(rows),
        "ts": float(len(rows)),
        "to_user": True,
    }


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
    assert shown_text(text) == "Before\n[shown in KT]\nAfter"
    assert shown_text("```\n<ui>\n```") == "```\n<ui>\n```"
