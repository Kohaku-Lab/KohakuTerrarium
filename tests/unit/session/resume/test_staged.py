"""Unit tests for :mod:`kohakuterrarium.session.resume.staged`."""

import pytest

from kohakuterrarium.session.resume.staged import sent_name, staged_path

TOKEN = "0123456789abcdef" * 2


def test_a_copy_tells_the_name_it_was_sent_under():
    staged = staged_path(TOKEN, "night_ab12.kohakutr")
    assert staged == f"resume/{TOKEN}/night_ab12.kohakutr"
    older = f"resume/{TOKEN}-night_ab12.kohakutr"
    for one in (staged, older):
        for path in (one, f"C:/kt/{one}".replace("/", "\\"), f"/home/kt/{one}"):
            assert sent_name(path) == "night_ab12.kohakutr"


@pytest.mark.parametrize(
    "path, name",
    [
        (f"/kt/sessions/{TOKEN}-mine.kohakutr", f"{TOKEN}-mine.kohakutr"),
        ("/kt/resume/plain.kohakutr", "plain.kohakutr"),
        (f"/kt/resume/{TOKEN}-", f"{TOKEN}-"),
        ("alone.kohakutr", "alone.kohakutr"),
        ("", ""),
    ],
)
def test_any_other_file_keeps_its_name(path, name):
    assert sent_name(path) == name
