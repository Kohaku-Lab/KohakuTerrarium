"""What a computer needs before a phone can run on it."""

import sys

from kohakuterrarium.computer.android import acceleration
from kohakuterrarium.computer.android.acceleration import missing_acceleration


def test_each_system_is_told_its_own_way(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(acceleration, "_windows_hypervisor", lambda: False)
    assert "Windows Hypervisor Platform" in missing_acceleration()
    monkeypatch.setattr(acceleration, "_windows_hypervisor", lambda: True)
    assert missing_acceleration() == ""
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(acceleration.os, "access", lambda path, mode: False)
    assert "/dev/kvm" in missing_acceleration()
    monkeypatch.setattr(sys, "platform", "darwin")
    assert missing_acceleration() == ""


def test_a_windows_without_the_feature_has_no_hypervisor(monkeypatch):
    monkeypatch.setattr(acceleration, "find_library", lambda name: None)
    assert acceleration._windows_hypervisor() is False
