"""Why a session or a config could not be used, in the languages of the user."""

from functools import lru_cache

import kohakuterrarium.session.occupancy.open_words as open_words
import kohakuterrarium.session.repair.words as damage_words
from kohakuterrarium.utils.deferred import deferred

config_reason = deferred("kohakuterrarium.core.config.words:in_all_languages")


def said_in_all(text: str) -> dict[str, str]:
    """``text``, a reason in English, in every language of the page; empty without one."""
    return dict(_said_in_all(text))


@lru_cache(maxsize=256)
def _said_in_all(text: str) -> dict[str, str]:
    return (
        damage_words.in_all_languages(text)
        or open_words.in_all_languages(text)
        or config_reason(text)
    )


__all__ = ["said_in_all"]
