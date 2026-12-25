"""Which files may be mapped into memory: a mapped page of a lost drive ends the process."""

import os
from pathlib import Path

import pytest

from kohakuterrarium.utils.file.share import beside_program


def _elsewhere():
    if os.name != "nt":
        return "/dev/fd" if os.path.isdir("/dev/fd") else "/proc"
    there = {
        letter for letter in "ABDEFGHIJKLMNOPQRSTUVWXYZ" if Path(f"{letter}:/").exists()
    }
    return next(f"{letter}:/" for letter in "ZYXWVUTSRQP" if letter not in there)


@pytest.mark.parametrize(
    ("path", "same"),
    [
        (os.__file__, True),
        (Path(os.__file__).with_name("not there") / "s.kohakutr", True),
        (_elsewhere(), False),
        (Path(_elsewhere()) / "s.kohakutr", False),
    ],
)
def test_only_the_drive_of_the_program_counts_as_its_own(path, same):
    assert beside_program(path) is same
