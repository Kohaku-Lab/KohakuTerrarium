"""``utils/page_links.py``: links into the page, and their words where no page is."""

import pytest

from kohakuterrarium.utils.page_links import links_as_words, page_address

LINK = f"See [Log files]({page_address('settings/software/logs')}), then go on."


def test_only_a_link_into_the_page_loses_its_address():
    assert links_as_words(LINK) == "See Log files, then go on."
    other = "[a](https://x.example/?open=b) [c](/api/files) [ ] task"
    assert links_as_words(other) == other


@pytest.mark.parametrize("text", [LINK, "a [ ] b\n- [x](https://e.example) [y] z"])
def test_a_growing_text_never_shows_what_is_taken_back(text):
    shown = ""
    for end in range(len(text) + 1):
        now = links_as_words(text[:end], final=False)
        assert now.startswith(shown)
        shown = now
    assert links_as_words(text).startswith(shown)


def test_a_bracket_alone_holds_nothing_back_for_long():
    text = "a [" + "x" * 100
    assert links_as_words(text, final=False) == text
