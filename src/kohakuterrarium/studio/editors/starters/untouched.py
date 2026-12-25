"""Whether a prompt still says only what a new creature starts with."""

import re
from functools import cache

from kohakuterrarium.studio.editors.starters.catalog import DEFAULT_STARTER, get_starter
from kohakuterrarium.studio.editors.templates import render_string

_NAME = "NAME"


@cache
def _standard() -> re.Pattern[str]:
    form = get_starter("creatures", DEFAULT_STARTER).form
    said = render_string(form["prompt"], name=_NAME, purpose="").strip()
    return re.compile(re.escape(said).replace(_NAME, r"[\w.-]+"))


def is_untouched(prompt: str) -> bool:
    """Whether ``prompt`` is that of the usual starter, under whatever name."""
    return _standard().fullmatch(prompt.replace("\r\n", "\n").strip()) is not None


__all__ = ["is_untouched"]
