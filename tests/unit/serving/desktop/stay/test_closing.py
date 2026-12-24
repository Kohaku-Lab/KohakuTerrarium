"""``stay/closing.py``: what the window asks, and when the server ends with it."""

from types import SimpleNamespace

from kohakuterrarium.serving.desktop.stay.closing import Closing

KEY = "global.quitConfirmation"


class _Closing(list):
    def __iadd__(self, handler):
        self.append(handler)
        return self


class _Window:
    """Closes like pywebview: the handlers run, then the user is asked."""

    def __init__(self):
        self.events = SimpleNamespace(closing=_Closing())
        self.asked = []
        self.closing = Closing(self)
        self.closing.attach()
        self.localization = {KEY: "Really quit?"}

    def expose(self, *functions):
        self.page = {function.__name__: function for function in functions}

    def destroy(self):
        for handler in self.events.closing:
            handler()
        self.asked.append(self.localization[KEY])


def test_closing_asks_what_the_page_says_and_quitting_the_usual():
    window = _Window()
    window.destroy()
    window.page["set_closing_question"]("Your Gems goes on.")
    window.destroy()
    assert not window.closing.quits
    window.page["quit_app"]()
    assert window.closing.quits
    # The user said no; the next closing is an ordinary one.
    window.destroy()
    assert not window.closing.quits
    window.page["set_closing_question"]("")
    window.destroy()
    window.page["quit_app"]("It sleeps then. Quit?")
    usual, gem = "Really quit?", "Your Gems goes on."
    assert window.asked == [usual, gem, usual, gem, usual, "It sleeps then. Quit?"]


def test_a_window_that_closes_without_the_event_still_quits():
    window = _Window()
    window.events.closing.clear()
    window.page["quit_app"]()
    assert window.closing.quits
