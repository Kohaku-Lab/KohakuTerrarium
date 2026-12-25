"""Unit tests for :mod:`kohakuterrarium.utils.network.host_api`."""

import os
from ipaddress import ip_address

import pytest

from kohakuterrarium.utils.network import host_api
from kohakuterrarium.utils.network import lan_address


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(host_api, "_announced", {})


def _foreign(pid: int, port: int) -> None:
    folder = host_api._announcements()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{pid}-{port}").touch()


class TestAnnounce:
    def test_an_announced_port_is_listed_until_withdrawn(self):
        assert host_api.ports() == ()
        host_api.announce(8001)
        host_api.announce(8001)
        assert host_api.ports() == (8001,)
        host_api.withdraw(8001)
        assert host_api.ports() == ()
        assert list(host_api._announcements().iterdir()) == []

    def test_a_port_announced_by_another_live_server_is_listed(self):
        host_api.announce(8002)
        _foreign(os.getppid(), 8001)
        assert host_api.ports() == (8001, 8002)

    def test_the_entry_of_a_dead_server_is_dropped(self, monkeypatch):
        _foreign(4242, 8001)
        monkeypatch.setattr(host_api, "_alive", lambda pid: False)
        assert host_api.ports() == ()
        assert list(host_api._announcements().iterdir()) == []

    def test_listing_ports_creates_nothing(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
        assert host_api.ports() == ()
        assert list(tmp_path.iterdir()) == []

    def test_unrelated_files_are_ignored(self):
        folder = host_api._announcements()
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "notes.txt").touch()
        (folder / "12-abc").touch()
        assert host_api.ports() == ()

    def test_an_unwritable_config_folder_still_lists_the_port(self, monkeypatch):
        def refuse(*args, **kwargs):
            raise OSError("read-only")

        monkeypatch.setattr(host_api.Path, "touch", refuse)
        host_api.announce(8003)
        assert host_api.ports() == (8003,)

    def test_other_kinds_are_listed_only_when_asked_for(self):
        host_api.announce(8001)
        host_api.announce(8100, host_api.LAB)
        folder = host_api._announcements()
        (folder / f"{os.getppid()}-8765-mcp").touch()
        assert host_api.ports() == (8001,)
        assert host_api.ports(host_api.LAB, host_api.MCP) == (8100, 8765)
        host_api.withdraw(8100)
        assert host_api.ports(host_api.LAB) == ()

    def test_liveness_follows_the_process_table(self):
        assert host_api._alive(os.getpid()) is True
        assert host_api._alive(2**22 + 12345) is False


class TestIsOwnServer:
    def test_every_address_of_this_machine_counts_and_no_other(self):
        host_api.announce(8100, host_api.LAB)
        loopback, elsewhere = map(ip_address, ("127.0.0.1", "192.0.2.1"))
        assert host_api.is_own_server(loopback, 8100)
        assert host_api.is_own_server(ip_address("::1"), 8100)
        assert not host_api.is_own_server(loopback, 5173)
        assert not host_api.is_own_server(elsewhere, 8100)

    def test_an_interface_address_is_told_by_binding_to_it(self, monkeypatch):
        host_api.announce(8001)
        bound = []

        class Probe:
            def __init__(self, *args):
                pass

            __enter__ = lambda self: self  # noqa: E731
            __exit__ = lambda self, *exc: None  # noqa: E731

            def bind(self, target):
                bound.append(target)
                if target[0] != "192.168.7.7":
                    raise OSError("not mine")

        monkeypatch.setattr(lan_address.socket, "socket", Probe)
        assert host_api.is_own_server(ip_address("192.168.7.7"), 8001)
        assert not host_api.is_own_server(ip_address("192.168.7.8"), 8001)
        assert bound == [("192.168.7.7", 0), ("192.168.7.8", 0)]
