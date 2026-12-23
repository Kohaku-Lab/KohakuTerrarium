"""The bytes of the messages, against the examples in scrcpy's own tests."""

from kohakuterrarium.computer.android.hand import messages


def test_a_key():
    assert messages.key(messages.UP, 66, 0x41) == bytes.fromhex(
        "00 01 00000042 00000000 00000041"
    )


def test_a_text():
    assert messages.text("hello, world!") == b"\x01\x00\x00\x00\x0dhello, world!"


def test_a_touch():
    assert messages.touch(messages.DOWN, 100, 200, (1080, 1920)) == bytes.fromhex(
        "02 00 0000000000000000 00000064 000000c8 0438 0780 ffff 00000000 00000000"
    )
    assert messages.touch(messages.UP, 0, 0, (1, 1))[22:24] == b"\x00\x00"


def test_a_turn_of_the_wheel():
    assert messages.scroll(260, 1026, 16, 16, (1080, 1920)) == bytes.fromhex(
        "03 00000104 00000402 0438 0780 7fff 8001 00000000"
    )
    assert messages.scroll(0, 0, 0, 99, (1, 1)) == messages.scroll(0, 0, 0, 16, (1, 1))


def test_a_paste():
    assert messages.paste(0x0102030405060708, "é") == bytes.fromhex(
        "09 0102030405060708 01 00000002 c3a9"
    )
