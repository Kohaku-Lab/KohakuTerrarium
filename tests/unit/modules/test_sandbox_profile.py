"""The levels of the sandbox: which is the stricter, how two meet, what a name means."""

from pathlib import PurePosixPath

import pytest

from kohakuterrarium.modules.sandbox.config import SandboxConfig
from kohakuterrarium.modules.sandbox.parse import parse_profile
from kohakuterrarium.modules.sandbox.presets import PURE, SHELL, WORKSPACE, get_profile
from kohakuterrarium.modules.sandbox.profile import (
    SandboxProfile,
    narrower_axis,
    profile_intersection,
    risk_max,
    wider_axis,
)
from kohakuterrarium.modules.sandbox.violations import ProfileViolation


@pytest.mark.parametrize("axis", ["fs_read", "fs_write", "network", "syscall", "risk"])
def test_a_level_nobody_knows_is_refused(axis):
    with pytest.raises(ValueError, match=axis):
        SandboxProfile(**{axis: "nonsense"})


def test_a_profile_is_closed_unless_it_says_otherwise_and_survives_being_written():
    closed = SandboxProfile.from_dict({})
    assert (closed.fs_read, closed.fs_write) == ("deny", "deny")
    assert (closed.network, closed.risk) == ("deny", "safe")
    profile = SandboxProfile(
        name="custom",
        fs_read="broad",
        fs_write="workspace",
        network="allow",
        syscall="shell",
        risk="high",
        fs_deny=(PurePosixPath("/secret"), "/other"),
        network_allowlist=("API.EXAMPLE.COM",),
    )
    assert profile.fs_deny == ("/secret", "/other")
    assert profile.network_allowlist == ("api.example.com",)
    assert SandboxProfile.from_dict(profile.to_dict()) == profile
    changed = profile.with_overrides(network="deny")
    assert (changed.network, changed.fs_read) == ("deny", "broad")


@pytest.mark.parametrize(
    "axis, strict, loose",
    [
        ("fs_read", "deny", "workspace"),
        ("fs_read", "workspace", "broad"),
        ("fs_write", "deny", "workspace"),
        ("fs_write", "workspace", "broad"),
        ("network", "deny", "allow"),
        ("syscall", "fs", "shell"),
    ],
)
def test_the_order_of_the_levels(axis, strict, loose):
    for pair in ((strict, loose), (loose, strict)):
        assert narrower_axis(axis, *pair) == strict
        assert wider_axis(axis, *pair) == loose
        met = profile_intersection(*(SandboxProfile(**{axis: v}) for v in pair))
        assert getattr(met, axis) == strict


def test_two_profiles_meet_at_the_higher_risk_and_forbid_what_either_forbids():
    assert risk_max("safe", "high") == "high" and risk_max("low", "medium") == "medium"
    met = profile_intersection(
        SandboxProfile(fs_deny=("/a",), risk="low"),
        SandboxProfile(fs_deny=("/b",), risk="high"),
    )
    assert set(met.fs_deny) == {"/a", "/b"} and met.risk == "high"


@pytest.mark.parametrize(
    "one, other, both",
    [
        # no list is no restriction
        ((), ("x.com",), ("x.com",)),
        (("x.com",), (), ("x.com",)),
        (("x.com", "y.com"), ("y.com", "z.com"), ("y.com",)),
    ],
)
def test_the_hosts_two_profiles_allow(one, other, both):
    met = profile_intersection(
        SandboxProfile(network="allow", network_allowlist=one),
        SandboxProfile(network="allow", network_allowlist=other),
    )
    assert met.network_allowlist == both


@pytest.mark.parametrize(
    "value, name",
    [
        (None, "WORKSPACE"),
        ("", "WORKSPACE"),
        ("workspace", "WORKSPACE"),
        ("read-only", "READ_ONLY"),
        ("readonly", "READ_ONLY"),
        ("PURE", "PURE"),
        ({"fs_read": "broad", "name": "own"}, "own"),
        (SHELL, "SHELL"),
    ],
)
def test_what_a_setting_names(value, name):
    assert parse_profile(value).name == name


def test_words_of_another_version_still_load():
    old = {"env": "filtered", "tmp": "private", "syscall": "any", "network": "deny"}
    assert parse_profile(old) == parse_profile({"syscall": "shell", "network": "deny"})


def test_the_presets_are_as_strict_as_their_names():
    with pytest.raises(ValueError, match="teleport"):
        get_profile("teleport")
    assert (PURE.fs_read, PURE.fs_write, PURE.network) == ("deny", "deny", "deny")
    assert (SHELL.syscall, SHELL.network, SHELL.risk) == ("shell", "allow", "high")


def test_settings_of_one_axis_go_over_the_profile():
    config = SandboxConfig(fs_read="deny", network="deny", fs_deny=("/etc/secret",))
    cap = config.effective_cap()
    assert (cap.fs_read, cap.network) == ("deny", "deny")
    assert cap.fs_write == WORKSPACE.fs_write and "/etc/secret" in cap.fs_deny


def test_a_violation_says_what_was_refused_by_which_profile():
    violation = ProfileViolation("network", "connect", "allow", PURE)
    assert all(word in str(violation) for word in ("connect", "network", "PURE"))
    told = violation.to_dict()
    assert (told["axis"], told["requested"]) == ("network", "allow")
    assert told["profile"]["name"] == "PURE"
    own = ProfileViolation("fs_write", "write", "workspace", PURE, message="custom")
    assert str(own) == "custom"
