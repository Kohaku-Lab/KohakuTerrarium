"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.keys.stack`."""

from kohakuterrarium.builtins.ktui.keys.stack import BASE, SIDE, Place, Stack

DETAIL = Place(area=SIDE, item="trace:a:1")


def test_a_page_opens_over_the_conversation_and_esc_returns():
    stack = Stack()
    here = stack.page(BASE, "graph")
    assert here == Place(page="graph")
    assert stack.back(here) == BASE
    assert stack.back(BASE) is None


def test_page_keys_between_pages_replace():
    stack = Stack()
    here = BASE
    for page in ("graph", "status", "debug", "graph"):
        here = stack.page(here, page)
    assert len(stack) == 1 and stack.back(here) == BASE


def test_a_page_key_in_a_jump_from_a_page_keeps_only_the_base():
    stack = Stack()
    status = stack.page(DETAIL, "status")
    settings = stack.go(status, Place(page="settings"))
    debug = stack.page(settings, "debug")
    assert stack.back(debug) == DETAIL


def test_a_detail_opened_from_a_page_returns_there():
    stack = Stack()
    page = stack.page(BASE, "status")
    here = stack.go(page, DETAIL)
    assert stack.back(here) == page
    assert stack.back(page) == BASE


def test_opening_a_conversation_leaves_nothing_to_go_back_to():
    stack = Stack()
    stack.go(stack.page(BASE, "status"), DETAIL)
    assert stack.conversation() == BASE and len(stack) == 0
    # a detail still beside it closes by itself
    assert stack.back(DETAIL) == BASE


def test_a_step_that_would_change_nothing_is_skipped():
    stack = Stack()
    page = stack.page(BASE, "status")
    stack.go(page, DETAIL)
    # the detail was closed some other way: the user is on the page already
    assert stack.back(page) == BASE
    assert stack.go(page, page) == page and len(stack) == 0
