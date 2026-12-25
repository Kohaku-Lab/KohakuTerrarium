"""Which keys write a sign, on keyboards that have it in different places."""

import pytest

from kohakuterrarium.computer.macos.hand.keys import keys_of

US = {
    (): {28: "8", 24: "=", 44: "/", 30: "]", 18: "1"},
    ("shift",): {28: "*", 24: "+", 44: "?", 30: "}", 18: "!"},
    ("option",): {28: "•"},
}
GERMAN = {
    (): {28: "8", 30: "+", 26: "7", 23: "5", 42: "#"},
    ("shift",): {28: "(", 30: "*", 26: "/", 23: "%", 42: "'"},
    ("option",): {23: "[", 26: "|"},
}
FRENCH = {
    (): {28: "!", 24: "-", 26: "è", 42: "`"},
    ("shift",): {28: "8", 24: "_", 26: "7", 42: "£"},
}


@pytest.mark.parametrize(
    ("layout", "sign", "keys"),
    [
        (US, "*", (["shift"], "8")),
        (US, "/", ([], "/")),
        (US, "+", ([], "+")),
        (US, "ß", None),
        # the driver holds shift for a plus, which this key does without
        (GERMAN, "+", ([], "]")),
        (GERMAN, "*", (["shift"], "]")),
        (GERMAN, "[", (["option"], "5")),
        # a digit needs shift there
        (FRENCH, "7", (["shift"], "è")),
    ],
)
def test_a_sign_is_found_where_the_layout_has_it(layout, sign, keys):
    assert keys_of(sign, layout) == keys
