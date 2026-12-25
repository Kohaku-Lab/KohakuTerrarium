"""Where esc leads back to after pages, jumps and details."""

from kohakuterrarium.builtins.ktui.keys.stack import BASE, Place, Stack

DETAIL = Place(area="detail", item="trace:a:1")


def test_pages_replace_each_other_over_the_conversation():
    stack, here = Stack(), BASE
    for page in ("graph", "work", "debug", "graph"):
        here = stack.page(here, page)
        assert here == Place(page=page)
    assert len(stack) == 1 and stack.back(here) == BASE
    assert stack.back(BASE) is None


def test_a_jump_goes_back_step_by_step_and_a_page_key_ends_it():
    stack = Stack()
    page = stack.page(BASE, "work")
    here = stack.go(page, DETAIL)
    assert stack.back(here) == page and stack.back(page) == BASE

    settings = stack.go(stack.page(DETAIL, "work"), Place(page="settings"))
    assert stack.back(stack.page(settings, "debug")) == DETAIL


def test_a_conversation_leaves_nothing_to_go_back_to():
    stack = Stack()
    stack.go(stack.page(BASE, "work"), DETAIL)
    assert stack.conversation() == BASE and len(stack) == 0
    assert stack.back(DETAIL) == BASE, "a detail beside it closes by itself"


def test_a_step_that_would_change_nothing_is_skipped():
    stack = Stack()
    page = stack.page(BASE, "work")
    stack.go(page, DETAIL)
    assert stack.back(page) == BASE, "the detail was closed some other way"
    assert stack.go(page, page) == page and len(stack) == 0
