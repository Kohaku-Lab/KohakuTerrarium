"""Unit tests for :mod:`kohakuterrarium.session.memory.query`."""

import pytest

from kohakuterrarium.session.memory.query import (
    join_words,
    keyword_expressions,
    match_position,
    same_text,
    split_words,
)


@pytest.mark.parametrize(
    "text",
    [
        "plain words",
        "琥珀生態瓶的搜尋",
        "mixed 搜尋 text",
        "かなカナ 한국어",
        "é ünï",
        "",
    ],
)
def test_index_form_reads_back_unchanged(text):
    assert join_words(split_words(text)) == text
    assert same_text(text, split_words(text))


def test_a_text_that_cannot_be_stored_gets_a_storable_form():
    broken = "half \ud83d pair"
    split_words(broken).encode("utf-8")
    assert same_text(broken, join_words(split_words(broken)))
    assert not same_text("one", "two")


def test_every_word_is_asked_for_before_any_word():
    every, some = keyword_expressions("how does the store lock files?")
    assert every.count(" AND ") == 5
    assert some == '"store" OR "lock" OR "files?"'


def test_quotes_keep_words_together_and_do_not_leak_into_the_syntax():
    every, some = keyword_expressions('"store thread" lock')
    assert every == '"store thread" AND "lock"'
    assert some == '"store thread" OR "lock"'
    (only,) = keyword_expressions('say"')
    assert only == '"say "'


def test_a_cjk_run_is_also_asked_for_in_pairs():
    whole, pairs = keyword_expressions("搜尋功能")
    assert join_words(whole) == '"搜尋功能"'
    assert join_words(pairs) == '"搜尋" OR "尋功" OR "功能"'


@pytest.mark.parametrize("query", ["", "   ", "?!", "* - ()"])
def test_a_query_without_words_asks_for_nothing(query):
    assert keyword_expressions(query) == []


def test_only_filler_words_are_still_asked_for():
    every, some = keyword_expressions("how is it")
    assert "how" in every and "how" in some


@pytest.mark.parametrize(
    "text,query,found",
    [
        ("The Lock file", "lock FILE", "Lock file"),
        ("a store and its lockfile", "the lockfile", "lockfile"),
        ("琥珀生態瓶的搜尋", "怎麼搜尋", "搜尋"),
        ("nothing here", "absent", None),
        ("the a an", "the", None),
    ],
)
def test_position_of_the_most_telling_part(text, query, found):
    position = match_position(text, query)
    assert position == (-1 if found is None else text.index(found))
