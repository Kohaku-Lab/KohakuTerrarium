"""How the page looks and what it tells, in every browser of the user."""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.studio.identity.ui_prefs import load_prefs, save_prefs
from kohakuterrarium.studio.manage.know.settings.write.kinds import (
    Value,
    Writer,
    group,
    one_of,
    switch,
)

LANGUAGES = ("en", "zh-TW", "zh-CN", "ja", "de", "ko")
SMALLEST, LARGEST = 0.6, 2.0
# What the page does where nothing was ever chosen or stored as a default.
_UNSET = {
    "kt-locale": "en",
    "kt-reading-size": "default",
    "kt.attention.notificationPreview": True,
}
_HOLDS = (
    "Every open page shows it within seconds, one opened later from the start; ktui "
    "follows with the theme and the notifications."
)
# The name a manager uses, the stored key, and what it is about.
_SWITCHES = {
    "notifications": ("systemNotifications", "notifications of the system"),
    "notify_waiting": ("notifyWaiting", "one when a creature waits for the user"),
    "notify_done": ("notifyCompletion", "one when a turn is done"),
    "notify_words": ("notificationPreview", "the words of the message in it"),
    "sound": ("attentionSound", "sounds"),
    "sound_waiting": ("soundWaiting", "one when a creature waits for the user"),
    "sound_done": ("soundCompletion", "one when a turn is done"),
    "title": ("dynamicTitle", "the title of the browser tab tells it"),
    "badge_done": ("completionBadge", "a badge on a session that is done"),
    "badge_waiting": ("inputRequiredBadge", "a badge on a session that waits"),
    "badge_icon": ("faviconBadge", "a badge on the icon of the tab"),
    "window": ("desktopAttention", "the window of the desktop app asks for attention"),
}


def _zoom(given: Any) -> float:
    text = str(given).strip()
    factor = float(text.removesuffix("%")) / (100 if text.endswith("%") else 1)
    if not SMALLEST <= factor <= LARGEST:
        raise ValueError(given)
    return round(factor, 2)


def _group(values: dict[str, tuple[str, str, Callable[[Any], Any]]]) -> Writer:
    """Preferences by name: the stored key, what it takes, and how it is parsed."""

    def reader(key: str) -> Callable[[Any], Any]:
        return lambda here: load_prefs(here.reach.user_id).get(key, _UNSET.get(key))

    def save(here: Any, new: dict[str, Any]) -> None:
        save_prefs(
            {values[name][0]: value for name, value in new.items()},
            user_id=here.reach.user_id,
            everywhere=True,
        )

    return group(
        [
            Value(name, takes, reader(key), parse)
            for name, (key, takes, parse) in values.items()
        ],
        save,
        _HOLDS,
    )


_ZOOM = f"a factor from {SMALLEST} to {LARGEST:g}, 1 is normal"

LOOK = _group(
    {
        "theme": (
            "theme",
            "dark, light or system",
            one_of("dark", "light", "system"),
        ),
        "language": ("kt-locale", ", ".join(LANGUAGES), one_of(*LANGUAGES)),
    }
)
DISPLAY = _group(
    {
        "zoom": ("kt-desktop-zoom", f"on a computer: {_ZOOM}", _zoom),
        "phone_zoom": ("kt-mobile-zoom", f"on a phone: {_ZOOM}", _zoom),
        "text_size": (
            "kt-reading-size",
            "of conversations: smaller, default or larger",
            one_of("smaller", "default", "larger"),
        ),
    }
)
NOTIFICATIONS = _group(
    {
        name: (f"kt.attention.{key}", f"on or off: {about}", switch)
        for name, (key, about) in _SWITCHES.items()
    }
)

__all__ = ["DISPLAY", "LANGUAGES", "LOOK", "NOTIFICATIONS"]
