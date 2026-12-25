"""Whether what was typed or pressed is seen on the screen."""

import time
from collections.abc import Callable
from typing import Any

from PIL import Image, ImageChops

# How long a program has to show text or a key; a busy one takes more than a second.
TYPED_S, PRESSED_S, LOOK_EVERY_S = 1.5, 1.5, 0.03
# Copying shows nothing in any program.
NEVER_SEEN = {"ctrl+c", "ctrl+insert"}
# A letter changes more than a caret that blinks.
WRITTEN_PIXELS = 4
MOVE_THE_CARET = frozenset(
    "left right up down home end movehome arrowleft arrowright arrowup arrowdown".split()
)
TYPED_UNSEEN = (
    "typed, but nothing was seen to change within {seconds:g} s, which a slow program may "
    "need: look whether the text is there before you type it again, and click where it is "
    "to go"
)
PRESSED_UNSEEN = (
    "{keys} was pressed, but nothing was seen to change within {seconds:g} s; look before "
    "you press it again"
)

Look = Callable[[], Image.Image]


def written(before: Image.Image, now: Image.Image, least: int = WRITTEN_PIXELS) -> bool:
    """Whether more changed than a caret that blinks."""
    if before.size != now.size:
        return True
    box = ImageChops.difference(before, now).getbbox()
    return box is not None and min(box[2] - box[0], box[3] - box[1]) >= least


def seen(step: dict[str, Any], before: Image.Image, now: Image.Image) -> bool:
    """Whether ``now`` shows an effect of ``step``, which may be a caret elsewhere."""
    key = step.get("keys", "").rpartition("+")[2].strip().lower()
    return written(before, now, 1 if key in MOVE_THE_CARET else WRITTEN_PIXELS)


def shows(
    before: Image.Image, look: Look, seconds: float, step: dict[str, Any] | None = None
) -> bool:
    """Wait until ``look`` shows an effect of ``step``, for ``seconds`` at most."""
    until = time.monotonic() + seconds
    while not seen(step or {}, before, look()):
        if time.monotonic() > until:
            return False
        time.sleep(LOOK_EVERY_S)
    return True


def seconds_for(step: dict[str, Any]) -> float:
    """How long to look for the effect of a step; 0 for one that shows none."""
    match step["do"]:
        case "type":
            return TYPED_S if step["text"].strip() else 0.0
        case "key" if "".join(step["keys"].lower().split()) not in NEVER_SEEN:
            return PRESSED_S
    return 0.0


def unseen(step: dict[str, Any]) -> dict[str, Any]:
    """What is said about a step of which nothing was seen."""
    if step["do"] == "type":
        return {"text": TYPED_UNSEEN.format(seconds=TYPED_S)}
    return {"text": PRESSED_UNSEEN.format(keys=step["keys"], seconds=PRESSED_S)}
