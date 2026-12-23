import pytest

from kohakuterrarium.api.remote_access.ways.base import WayError
from kohakuterrarium.api.remote_access.ways.setup.names import typed_host


@pytest.mark.parametrize(
    "typed, host",
    [
        ("kt.example.com", "kt.example.com"),
        (" https://KT.Example.com/path ", "kt.example.com"),
        ("kt.example.com.", "kt.example.com"),
        ("bücher.example", "xn--bcher-kva.example"),
    ],
)
def test_a_name_or_a_whole_address_is_taken(typed, host):
    assert typed_host(typed) == host


@pytest.mark.parametrize(
    "typed",
    ["", "kt", "-a.example.com", "a_b.example.com", "10.0.0.1", "a..b", "[::1]", "[x"]
    + ["a.example.com;b", "a" * 64 + ".example.com", "--token=x.example.com"],
)
def test_anything_else_is_refused(typed):
    with pytest.raises(WayError, match="name_invalid"):
        typed_host(typed)
