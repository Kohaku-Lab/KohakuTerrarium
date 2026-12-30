"""The refusal of a session that is open elsewhere, in every language of the page."""

import pytest

from kohakuterrarium.session.occupancy.open_words import (
    CHANGING,
    HERE,
    OPEN,
    in_all_languages,
)
from kohakuterrarium.utils.process.name import APP
from kohakuterrarium.utils.wording.sentences import LANGUAGES


@pytest.mark.parametrize(
    "named", [APP, "", "`kt setup`", "the KohakuTerrarium server on port 8001"]
)
def test_the_page_says_in_its_own_language_where_a_session_is_open(named):
    """Every name a process gives itself is known to the translations."""
    refusal = OPEN.format(
        name=named or "another process", pid=7, path="C:/x (1)/a.kohakutr"
    )
    said = in_all_languages(refusal)
    assert set(said) == {"en", *LANGUAGES}
    for language, text in said.items():
        assert "{" not in text and "a.kohakutr" not in text and "7" not in text
        if language != "en":
            assert "the Kohaku" not in text and "another process" not in text
        assert ("8001" in text) is ("8001" in named)
        assert ("`kt setup`" in text) is ("setup" in named)


@pytest.mark.parametrize("refusal", [HERE, CHANGING])
def test_a_page_tells_no_process_and_no_file_of_this_kt(refusal):
    """The user can neither find the process nor stop it."""
    said = in_all_languages(refusal.format(pid=4711, path="/data/x/a.kohakutr"))
    assert set(said) == {"en", *LANGUAGES}
    assert not any("4711" in text or "kohakutr" in text for text in said.values())
