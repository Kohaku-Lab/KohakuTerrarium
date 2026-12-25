"""The lessons on the pages of KT; the page shows them from the same file."""

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

FILE = Path(__file__).with_name("lessons.json")
TEXTS = Path(__file__).with_name("texts")
# What somebody new may want first.
WAYS = ("creature", "gem")


@dataclass(frozen=True)
class Lesson:
    """``after`` says what somebody can do after it. ``needs`` is what has to be there
    first: ``model``, ``session``, ``two`` (creatures in one session), ``pearl``,
    ``host`` (only who runs this KT has the page), or ``app`` (KT itself runs on a phone).
    ``phone`` has the steps there when they
    are others, None when a phone does not have it."""

    id: str
    place: str
    after: str
    steps: tuple[dict[str, Any], ...]
    phone: tuple[dict[str, Any], ...] | None = ()
    needs: str = ""

    def steps_on(self, layout: str) -> tuple[dict[str, Any], ...]:
        """The steps in the layout ``phone`` or any other."""
        return (self.phone or self.steps) if layout == "phone" else self.steps


@cache
def lessons() -> dict[str, Lesson]:
    known = json.loads(FILE.read_text("utf-8"))
    return {
        name: Lesson(
            name,
            about["place"],
            about["after"],
            tuple(about["steps"]),
            None if about.get("phone") is False else tuple(about.get("phone", ())),
            about.get("needs", ""),
        )
        for name, about in known.items()
    }


@cache
def texts(language: str) -> dict[str, str]:
    """The words of the lessons in ``language``, or in English."""
    file = TEXTS / f"{language}.json"
    return json.loads(
        (file if file.is_file() else TEXTS / "en.json").read_text("utf-8")
    )


__all__ = ["WAYS", "Lesson", "lessons", "texts"]
