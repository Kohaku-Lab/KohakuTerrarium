"""Whether what was typed or pressed is seen on the screen."""

import time
from collections.abc import Callable
from typing import Any

from PIL import Image, ImageChops

# How long a program has to show text, and a key, of which many show nothing.
TYPED_S, PRESSED_S, LOOK_EVERY_S = 0.6, 0.25, 0.03
# A letter changes more than a caret that blinks.
WRITTEN_PIXELS = 4
TYPED_UNSEEN = (
    "typed, but nothing is seen to have changed: look where the text went, and click "
    "where it is to go before you type it again"
)
PRESSED_UNSEEN = "{keys} was pressed, but nothing is seen to have changed"

Look = Callable[[], Image.Image]


def written(before: Image.Image, now: Image.Image) -> bool:
    """Whether more changed than a caret that blinks."""
    if before.size != now.size:
        return True
    box = ImageChops.difference(before, now).getbbox()
    return box is not None and min(box[2] - box[0], box[3] - box[1]) >= WRITTEN_PIXELS


def shows(before: Image.Image, look: Look, seconds: float) -> bool:
    """Wait until ``look`` shows something new, for ``seconds`` at most."""
    until = time.monotonic() + seconds
    while not written(before, look()):
        if time.monotonic() > until:
            return False
        time.sleep(LOOK_EVERY_S)
    return True


def seconds_for(step: dict[str, Any]) -> float:
    """How long to look for the effect of a step; 0 for one that shows none."""
    match step["do"]:
        case "type":
            return TYPED_S if step["text"].strip() else 0.0
        case "key":
            return PRESSED_S
    return 0.0


def unseen(step: dict[str, Any]) -> dict[str, Any]:
    """What is said about a step of which nothing was seen."""
    if step["do"] == "type":
        return {"text": TYPED_UNSEEN}
    return {"text": PRESSED_UNSEEN.format(keys=step["keys"])}
