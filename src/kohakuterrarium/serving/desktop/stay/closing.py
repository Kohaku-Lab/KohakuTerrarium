"""What the desktop window asks when it closes, and quitting KT from the page."""

from typing import Any

_QUESTION = "global.quitConfirmation"
MAX_QUESTION_CHARS = 500


class Closing:
    """Keeps apart a window that closes, whose server may go on, and quitting KT."""

    def __init__(self, window: Any) -> None:
        self._window = window
        # The window has its texts only once it is shown.
        self._usual: str | None = None
        self._question = ""
        self._quit_question = ""
        self._asked_to_quit = False
        self._quits = False

    def attach(self) -> None:
        """Let the page set the question and quit, and follow the window as it closes."""
        self._window.expose(self.set_closing_question, self.quit_app)
        self._window.events.closing += self._on_closing

    @property
    def quits(self) -> bool:
        """Whether the server has to end with the window in any case."""
        return self._quits or self._asked_to_quit

    def set_closing_question(self, text: str) -> bool:
        """What the window asks when it closes; the usual question for an empty text."""
        self._question = str(text)[:MAX_QUESTION_CHARS]
        return True

    def quit_app(self, question: str = "") -> bool:
        """Close the window and end the server, once the user has said yes."""
        self._quit_question = str(question)[:MAX_QUESTION_CHARS]
        self._asked_to_quit = True
        self._window.destroy()
        return True

    def _on_closing(self) -> None:
        # The user may still say no, so a request to quit holds for one closing.
        self._quits, self._asked_to_quit = self._asked_to_quit, False
        question = self._quit_question if self._quits else self._question
        texts = self._window.localization
        if self._usual is None:
            self._usual = texts[_QUESTION]
        texts[_QUESTION] = question or self._usual


__all__ = ["Closing"]
