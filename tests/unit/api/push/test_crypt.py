"""A push message against the example of the standard, and as another reader opens it."""

import pytest

from kohakuterrarium.api.push.crypt import (
    MOST_TEXT,
    check_device,
    new_key,
    public_of,
    sealed,
    signed,
    unb64,
)

from tests.helpers.network.push_service import Subscription, sender_of

# RFC 8291, section 5 and appendix A.
TEXT = b"When I grow up, I want to be a watermelon"
AUTH = "BTBZMqHH6r4Tts7J_aSIgg"
DEVICE = "q1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM94"
DEVICE_PUBLIC = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
SENDER = "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"
SALT = "DGv6ra1nlYgDCS1FRnbzlw"
BODY = (
    "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLoc"
    "InmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLV"
    "WGNWQexSgSxsj_Qulcy4a-fN"
)


def test_the_example_of_the_standard_byte_by_byte():
    given = {"step": 0, "salt": unb64(SALT), "private": SENDER}
    assert sealed(TEXT, DEVICE_PUBLIC, AUTH, **given) == unb64(BODY)
    # The reader of the tests is held to the same example.
    device = Subscription("rfc", DEVICE, AUTH)
    assert device.keys["p256dh"] == DEVICE_PUBLIC
    assert device.read(unb64(BODY)) == TEXT


@pytest.mark.parametrize("length", [0, 1, 510, 511, 512, 3000, MOST_TEXT])
def test_a_device_reads_its_message_and_its_length_tells_little(length):
    device = Subscription("one")
    text = b"x" * length
    body = sealed(text, **device.keys)
    assert device.read(body) == text
    near = sealed(text[:-1], **device.keys)
    assert abs(len(body) - len(near)) in (0, 512) or length == MOST_TEXT
    with pytest.raises(Exception):
        Subscription("another").read(body)


def test_the_sender_signs_for_one_service_and_not_for_long():
    private = new_key()
    header = signed("https://push.example:8443/a/b?c", private, "https://kt", 1000.4)
    key, claims = sender_of(header)
    assert key == public_of(private)
    assert (
        claims["aud"] == "https://push.example:8443" and claims["sub"] == "https://kt"
    )
    assert 1000 < claims["exp"] <= 1000 + 24 * 3600


@pytest.mark.parametrize(
    "keys",
    [
        ("", AUTH),
        (DEVICE_PUBLIC, "short"),
        (DEVICE_PUBLIC[:-4] + "AAAA", AUTH),
        ("%", AUTH),
    ],
)
def test_what_is_no_subscription_is_refused(keys):
    with pytest.raises(ValueError):
        check_device(*keys)
    with pytest.raises(ValueError):
        sealed(b"x" * (MOST_TEXT + 1), DEVICE_PUBLIC, AUTH)
