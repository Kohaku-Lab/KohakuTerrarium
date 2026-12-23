"""A process says which KT it is, and nothing private of its command line."""

import sys

import pytest

from kohakuterrarium.utils import host_api, process_name as naming
from kohakuterrarium.utils.process_name import process_name


@pytest.mark.parametrize(
    ("argv", "name"),
    [
        (["C:/bin/kt.exe", "run", "@kt-biome/creatures/general"], "`kt run`"),
        (["/usr/bin/kt", "--token=secret"], "`kt`"),
        (["/usr/bin/kt", "/home/me/secret"], "`kt`"),
        (["/usr/bin/pytest", "run"], ""),
        ([], ""),
    ],
)
def test_the_command_is_named_without_what_is_private(monkeypatch, argv, name):
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(naming, "own_port", lambda: None)
    assert process_name() == name


def test_a_server_is_named_by_its_port():
    host_api.announce(8123)
    try:
        assert process_name() == "the KohakuTerrarium server on port 8123"
    finally:
        host_api.withdraw(8123)
