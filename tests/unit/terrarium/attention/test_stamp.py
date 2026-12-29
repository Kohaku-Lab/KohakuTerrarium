"""Whom a message is for, with listeners on this machine and on others."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.terrarium.attention.hearers import Listener
from kohakuterrarium.terrarium.attention.outside import outside_id
from kohakuterrarium.terrarium.attention.stamp import misnamed, stamp

ANN, BOB = Listener("ann", "ann", active=True), Listener("bob", "bob", ("ben",))
ROOT = Listener("root", "root", follows=True)
UNKNOWN = Listener("?w2", "")
NOBODY, ALL = [], "*"


def _engine(*listeners):
    """An engine whose listeners all are on other machines."""
    link = SimpleNamespace(
        beside=lambda graph_id, channel: (),
        listeners_elsewhere=lambda graph_id, channel: list(listeners),
        listeners_changed=lambda: None,
    )
    graph = SimpleNamespace(listen_edges={}, creature_ids=set(), channels={})
    return SimpleNamespace(
        _broadcast_adapter=link,
        _creatures={},
        _topology=SimpleNamespace(graphs={"g": graph}),
    )


@pytest.mark.parametrize(
    ("listeners", "sender", "text", "named", "now"),
    [
        # The user: those at work in the channel, or everybody.
        ([ANN, BOB], None, "hello", NOBODY, ["ann"]),
        ([BOB, ROOT], None, "hello", NOBODY, ALL),
        ([BOB], None, "hello", NOBODY, ["bob"]),
        # A creature: only the one other listener, not counting who follows the team.
        ([ANN, BOB], "cem", "done", NOBODY, NOBODY),
        ([ANN, BOB], "ann", "done", NOBODY, ["bob"]),
        ([ANN, BOB, ROOT], "ann", "done", NOBODY, ["bob"]),
        ([ROOT], "ann", "done", NOBODY, ["root"]),
        # Names, also former ones, and the word for all.
        ([ANN, BOB], "cem", "@ben look", ["bob"], NOBODY),
        ([ANN, BOB], None, "@bob look", ["bob"], NOBODY),
        ([ANN, BOB], "cem", "@all look", ALL, NOBODY),
        # A name nobody has changes nothing.
        ([ANN, BOB], None, "@dora look", NOBODY, ["ann"]),
        # A machine that did not say yet who listens there: nobody waits for that, unless
        # there are two listeners in any case.
        ([UNKNOWN], "ann", "done", NOBODY, ALL),
        ([UNKNOWN, BOB], "ann", "done", NOBODY, ALL),
        ([UNKNOWN, ANN, BOB], "cem", "done", NOBODY, NOBODY),
    ],
)
def test_who_reads_a_message_at_once(listeners, sender, text, named, now):
    message = ChannelMessage(sender=sender or "human", content=text, sender_id=sender)
    stamp(_engine(*listeners), "g", "shop", message)
    assert (message.attention["named"], message.attention["now"]) == (named, now)


RUBY = outside_id("gem", "ruby")


@pytest.mark.parametrize(
    ("sender", "text", "answers", "named", "is_outside"),
    [
        # The user calls somebody from outside: nobody here begins a turn for it.
        (None, "@Ruby when?", None, NOBODY, True),
        (None, "@Ruby and @bob when?", None, ["bob"], True),
        (None, "sure?", RUBY, NOBODY, True),
        # So it is with the answer, but for whom that one names.
        (RUBY, "On Friday.", None, NOBODY, True),
        (RUBY, "@ann on Friday", None, ["ann"], True),
        (RUBY, "@all on Friday", None, ALL, True),
        # A creature calls nobody from outside.
        ("ann", "@Ruby when?", None, NOBODY, False),
        ("ann", "thanks", RUBY, NOBODY, False),
    ],
)
def test_who_is_called_from_outside_wakes_nobody_here(
    sender, text, answers, named, is_outside
):
    message = ChannelMessage(sender=sender or "human", content=text, sender_id=sender)
    if answers:
        message.quote = {"sender": "Ruby", "sender_id": answers, "text": "Friday"}
    if sender is None and "@Ruby" in text:
        message.attention = {"outside": {RUBY: "Ruby"}, "open": True}
    cem = Listener("cem", "cem", active=True)
    for _machine in range(2):
        stamp(_engine(ANN, BOB, cem), "g", "shop", message)
    marks = message.attention
    assert (marks["named"], marks["now"]) == (named, NOBODY)
    # Another machine may have a creature of the name that a creature writes.
    assert ("outside" in marks, "open" in marks) == (
        is_outside,
        "@Ruby" in text and not is_outside,
    )


def test_a_name_only_the_other_machine_knows_is_found_there():
    """Fault: ``@dora`` was lost when this machine did not know yet who listens there."""
    message = ChannelMessage(sender="ann", content="@dora look", sender_id="ann")
    stamp(_engine(UNKNOWN, BOB), "g", "shop", message)
    assert message.attention["open"]
    stamp(_engine(Listener("dora", "dora"), BOB), "g", "shop", message)
    assert message.attention == {"named": ["dora"], "now": []}
    # What is settled is not looked at again.
    stamp(_engine(BOB), "g", "shop", message)
    assert message.attention["named"] == ["dora"]


@pytest.mark.parametrize(
    ("text", "named", "now"),
    [("done", NOBODY, ["dora"]), ("@dora look", ["dora"], NOBODY)],
)
def test_who_was_just_coming_reads_at_once(text, named, now):
    """Fault: a message sent before its machine told of the only listener stood aside."""
    message = ChannelMessage(sender="ann", content=text, sender_id="ann")
    stamp(_engine(), "g", "shop", message)
    stamp(_engine(Listener("dora", "dora")), "g", "shop", message)
    assert message.attention == {"named": named, "now": now}


@pytest.mark.parametrize("sender", ["cem", None])
def test_a_new_listener_is_named_before_its_machine_told_of_it(sender):
    """Fault: ``@dora``, wired a moment ago, read nothing while ``ann`` was known."""
    message = ChannelMessage(sender="cem", content="@dora look", sender_id=sender)
    stamp(_engine(ANN), "g", "shop", message)
    stamp(_engine(ANN, Listener("dora", "dora")), "g", "shop", message)
    assert message.attention["named"] == ["dora"]


def test_who_the_sender_knew_to_wait_still_does():
    """The machine of ``bob`` does not know better who else reads it."""
    message = ChannelMessage(sender="cem", content="ask @human", sender_id="cem")
    stamp(_engine(ANN), "g", "shop", message)
    stamp(_engine(ANN, BOB), "g", "shop", message)
    assert (message.attention["named"], message.attention["now"]) == ([], ["ann"])


def test_who_writes_a_name_that_reaches_nobody_is_told():
    assert misnamed(_engine(ANN, BOB), "g", "shop", "@ann and @all") == ""
    told = misnamed(_engine(ANN, BOB), "g", "shop", "@dora look")
    assert "@dora" in told and "ann, bob" in told
    # Fault: a creature was told that nobody is called @human and wrote to the user twice.
    assert misnamed(_engine(ANN, BOB), "g", "shop", "@human it is done, @User") == ""
    assert misnamed(_engine(UNKNOWN), "g", "shop", "@dora look") == ""
