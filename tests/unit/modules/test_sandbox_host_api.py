"""Unit tests for :mod:`kohakuterrarium.modules.sandbox.host_api`."""

import os

import pytest

from kohakuterrarium.modules.sandbox import host_api


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(host_api, "_announced", set())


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

    @pytest.mark.skipif(os.name == "nt", reason="liveness is not probed on Windows")
    def test_liveness_follows_the_process_table(self):
        assert host_api._alive(os.getpid()) is True
        assert host_api._alive(2**22 + 12345) is False
