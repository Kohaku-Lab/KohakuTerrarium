import pytest

from kohakuterrarium.api.remote_access.entrance.address import Address


@pytest.mark.parametrize(
    "origin, host, same",
    [
        ("https://kt.example", "kt.example", True),
        ("https://kt.example", "KT.example:443", True),
        ("https://kt.example", "kt.example:80", False),
        ("https://kt.example", "kt.example.evil.test", False),
        ("https://kt.example", "kt.example@evil.test", False),
        ("https://kt.example", "evil@kt.example", False),
        ("https://kt.example", "127.0.0.1", False),
        ("https://kt.example", "", False),
        ("https://kt.example", "kt.example:port", False),
        ("https://kt.example", "[", False),
        ("http://192.168.1.5:8031", "192.168.1.5:8031", True),
        ("http://192.168.1.5:8031", "192.168.1.5", False),
        ("http://192.168.1.5:8031", "192.168.1.5:8001", False),
    ],
)
def test_only_the_address_itself_is_here(origin, host, same):
    assert Address(origin, "x").is_host(host) is same


def test_an_encrypted_address_uses_a_cookie_no_other_site_can_set():
    assert Address("https://kt.example", "x").cookie_name == "__Host-kt_device"
    assert Address("http://192.168.1.5:8031", "home").cookie_name == "kt_device"
    # Two KTs at one host, apart by their ports only, share the cookies of a browser.
    assert Address("https://kt.example", "x").cookie_names("1f") == ["__Host-kt_device"]
    at_home = Address("http://192.168.1.5:8031", "home")
    assert at_home.cookie_names("1f") == ["kt_device", "kt_device_1f"]
