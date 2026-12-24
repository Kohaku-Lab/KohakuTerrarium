"""Which part of a window gets the keys."""


class Listening:
    """Remembers it for each window, as one that is put away forgets it and then drops
    every key without a word."""

    def __init__(self, api) -> None:
        self._api = api
        self._last: dict[int, int] = {}

    def note(self, window: int) -> None:
        if part := self._api.listens(window):
            self._last[window] = part

    def again(self, window: int) -> bool:
        """Let the last part listen once more if none does now; ``False`` when it is
        gone. A window that never told of one is taken to listen."""
        self.note(window)
        if self._api.listens(window) or window not in self._last:
            return True
        return self._api.let_listen(window, self._last[window])
