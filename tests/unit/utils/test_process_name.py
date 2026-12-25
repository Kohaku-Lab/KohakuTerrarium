"""A process says which KT it is, and nothing private of its command line."""

import sys

import pytest

from kohakuterrarium.utils.network import host_api
from kohakuterrarium.utils.process import name as naming
from kohakuterrarium.utils.process.name import process_name


@pytest.fixture(autouse=True)
def a_process_of_its_own(monkeypatch):
    """Neither a name nor a port that another test of this process left."""
    monkeypatch.setattr(naming, "_given", "")
    monkeypatch.setattr(host_api, "_announced", {})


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
    assert process_name() == name


def test_a_server_is_named_by_its_port():
    host_api.announce(8123)
    try:
        assert process_name() == "the KohakuTerrarium server on port 8123"
    finally:
        host_api.withdraw(8123)
