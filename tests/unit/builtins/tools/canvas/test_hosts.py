"""Which hosts a page may load from."""

import pytest

from kohakuterrarium.builtins.tools.canvas.hosts import PRESETS, parse_allowed_hosts


@pytest.mark.parametrize(
    ("given", "hosts"),
    [
        (None, tuple(sorted(PRESETS["common"]))),
        ([], ()),
        (
            ["fonts", "CDN.Example.org", "fonts.gstatic.com"],
            ("cdn.example.org", "fonts.googleapis.com", "fonts.gstatic.com"),
        ),
        ("tailwind", ("cdn.tailwindcss.com",)),
    ],
)
def test_presets_and_hosts_mix(given, hosts):
    assert parse_allowed_hosts(given) == hosts


@pytest.mark.parametrize(
    "bad",
    [
        ["https://cdn.example.org"],
        ["cdn.example.org/path"],
        ["cdn.example.org:8443"],
        ["*.example.org"],
        ["localhost"],
        ["nopreset"],
        [""],
        ["evil.com; script-src *"],
        [3],
        {"common": True},
    ],
)
def test_anything_but_a_bare_host_or_preset_is_rejected(bad):
    with pytest.raises(ValueError):
        parse_allowed_hosts(bad)
