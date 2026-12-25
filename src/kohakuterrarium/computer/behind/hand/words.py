"""Reads the words in a picture of the desk, once something asks for them."""

from pathlib import Path
from typing import Any

from PIL import Image

from kohakuterrarium.computer.behind.hand.serving import HandError
from kohakuterrarium.computer.shared import reader

NO_WORDS = (
    "what reads words was missing when this desk started; if it was set up since, it "
    "works from the next start of the session. Until then look at the picture"
)
NEVER_WORDS = "words cannot be read on this computer; look at the picture"


class WordReader:
    """Reads with the networks in ``folder``, which it loads at the first reading; empty
    on a computer where nothing reads words."""

    def __init__(self, folder: str) -> None:
        self._folder = folder
        self._reader: Any = None

    def lines(self, image: Image.Image, left: int, top: int) -> list[dict[str, Any]]:
        """The lines in ``image``, which lies at that point of the desk (blocking)."""
        if not self._folder:
            raise HandError(NEVER_WORDS)
        if self._reader is None:
            if reader.onnxruntime is not None:
                reader.onnxruntime.disable_telemetry_events()
            self._reader = reader.open_reader(Path(self._folder))
            if self._reader is None:
                raise HandError(NO_WORDS)
        return self._reader.lines(image, left, top)
