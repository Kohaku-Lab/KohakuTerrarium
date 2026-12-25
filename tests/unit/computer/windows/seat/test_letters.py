"""Typing while an input method composes: it steps aside and comes back."""

import sys
from types import SimpleNamespace

import pytest

if sys.platform != "win32":
    pytest.skip("the second seat of Windows", allow_module_level=True)

from kohakuterrarium.computer.windows.seat.hand import letters

WINDOW, METHOD = 11, 22
JAPANESE, CHINESE = 0x4110411, 0x4040404
HIRAGANA, BOPOMOFO = 0x19, 0x1


class InputMethod:
    """The only keyboard of an account; ``closes`` is false for one that stays open."""

    def __init__(self, layout: int, mode: int, closes: bool = True) -> None:
        self.layout, self.mode, self.closes, self.opened = layout, mode, closes, 1

    def answer(self, what: int, value: int) -> int:
        match what:
            case 0x1:
                return self.mode
            case 0x2:
                self.mode = value
            case 0x5:
                return self.opened
            case 0x6 if self.closes or value:
                self.opened = value
        return 0

    @property
    def composes(self) -> bool:
        return bool(self.opened and self.mode & 0x9)

    def library(self, _name: str) -> SimpleNamespace:
        def send(_window, _message, what, value, _how, _wait, answer):
            answer._obj.value = self.answer(what, value)
            return 1

        def layouts(size, found):
            if found is not None:
                found[0] = self.layout
            return 1

        return SimpleNamespace(
            ImmGetDefaultIMEWnd=lambda window: METHOD,
            GetForegroundWindow=lambda: WINDOW,
            GetWindowThreadProcessId=lambda window, process: 1,
            GetGUIThreadInfo=lambda thread, about: 0,
            GetKeyboardLayout=lambda thread: self.layout,
            GetKeyboardLayoutList=layouts,
            SendMessageTimeoutW=send,
            **{
                name: lambda *_: 0
                for name in (
                    *("VkKeyScanExW", "MapVirtualKeyExW", "ToUnicodeEx"),
                    *("PostMessageW", "GetKeyState"),
                )
            },
        )


@pytest.mark.parametrize(
    "method",
    [
        InputMethod(JAPANESE, HIRAGANA),
        InputMethod(CHINESE, BOPOMOFO),
        InputMethod(CHINESE, BOPOMOFO, closes=False),
    ],
    ids=["japanese", "chinese", "stays open"],
)
def test_text_does_not_end_in_a_composition(monkeypatch, method):
    monkeypatch.setattr(letters.ctypes, "WinDLL", method.library)
    monkeypatch.setattr(letters, "_KEYS_TAKEN_S", 0)
    monkeypatch.setattr(letters, "_SWITCHED_S", 0)
    before = method.opened, method.mode
    fields = SimpleNamespace(takes_text=lambda: False)

    with letters.Letters(fields) as typing:
        assert typing.stroke("か") is None and not method.composes
        typing.moved_on()
        assert typing.stroke("a") is None and not method.composes
        assert not typing.is_slow
    assert (method.opened, method.mode) == before

    with letters.Letters(fields) as typing:
        typing.make_plain()
        assert not method.composes
    assert (method.opened, method.mode) == before
