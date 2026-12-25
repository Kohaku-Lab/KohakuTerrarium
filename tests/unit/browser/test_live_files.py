"""Files of the user that arrive in pieces: whole, by their own name, inside KT's folder."""

from pathlib import Path

import pytest

from kohakuterrarium.browser.errors import BrowserError
from kohakuterrarium.browser.live.files import HandedFiles


@pytest.fixture
def handed():
    files = HandedFiles()
    yield files
    files.forget()


def test_files_keep_their_names_and_stay_until_the_browser_closes(handed):
    handed.take(0, 0, "a.txt", b"one ")
    handed.take(0, 4, "a.txt", b"two")
    handed.take(1, 0, "a.txt", b"")
    first = [Path(path) for path in handed.chosen([7, 0])]
    # a second choice, while the page may not have sent the first one yet
    handed.take(0, 0, "../../b.txt", b"three")
    (second,) = [Path(path) for path in handed.chosen([5])]
    assert [path.read_bytes() for path in [*first, second]] == [
        b"one two",
        b"",
        b"three",
    ]
    assert [path.name for path in [*first, second]] == ["a.txt", "a.txt", "b.txt"]
    assert second.parents[2] == first[0].parents[2]
    handed.forget()
    assert not any(path.exists() for path in [*first, second])


@pytest.mark.parametrize("piece", [(0, 5), (0, 2), (1, 3), (2, 0)])
def test_a_file_with_a_piece_missing_is_not_handed_over(handed, piece):
    handed.take(0, 0, "a.txt", b"one ")
    with pytest.raises(BrowserError, match="whole"):
        handed.take(*piece, "a.txt", b"two")
    # the whole size, of which only four bytes came
    with pytest.raises(BrowserError, match="whole"):
        handed.chosen([7])
