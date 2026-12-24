"""Menus and lists that drop down as windows without a title, which the driver does not
show."""

from PIL import Image

from kohakuterrarium.computer.windows.hand.prints import Print


class Popups:
    """Has Windows draw such a window."""

    def __init__(self, api) -> None:
        self._api = api

    def picture(self, window: int) -> Image.Image | None:
        """The window as it is, also when others cover it; ``None`` for one with a
        title, or when it draws nothing."""
        frame = self._api.frame(window)
        if self._api.title(window) or min(frame[2:]) <= 0:
            return None
        drawn = Print(window)
        try:
            _, image = drawn.take(frame)
        finally:
            drawn.free()
        return image if image is not None and image.getbbox() else None
