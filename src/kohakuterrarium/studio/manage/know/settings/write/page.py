"""How the page looks and what it tells, on every device of the user."""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.studio.identity.ui_prefs import here as prefs_here
from kohakuterrarium.studio.identity.ui_prefs import save_prefs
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
    "All devices of the user take it over their own, open pages within seconds, the others "
    "when they are opened; ktui follows with the theme and the notifications. The value "
    "before is that of the computer KT runs on. For one device alone the user chooses there."
)
_SAME = "The computer KT runs on has it so already; the other devices of the user take it now."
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


def _now(here: Any) -> dict[str, Any]:
    return prefs_here(here.reach.user_id)


def _zoom(given: Any) -> float:
    text = str(given).strip()
    factor = float(text.removesuffix("%")) / (100 if text.endswith("%") else 1)
    if not SMALLEST <= factor <= LARGEST:
        raise ValueError(given)
    return round(factor, 2)


def _group(
    values: dict[str, tuple[str, str, Callable[[Any], Any]]], holds: str = _HOLDS
) -> Writer:
    """Preferences by name: the stored key, what it takes, and how it is parsed."""

    def reader(key: str) -> Callable[[Any], Any]:
        return lambda here: _now(here).get(key, _UNSET.get(key))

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
        holds,
        same=_SAME,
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
OPEN_FILE_KEY = "kt.workspace.tellOpenFile"


def _save_open_file(here: Any, new: dict[str, Any]) -> None:
    value = {None: None, True: "1", False: "0"}[new["tell"]]
    save_prefs({OPEN_FILE_KEY: value}, user_id=here.reach.user_id, everywhere=True)


OPEN_FILE = group(
    [
        Value(
            "tell",
            "on or off",
            lambda here: _now(here).get(OPEN_FILE_KEY, "1") != "0",
            switch,
        )
    ],
    _save_open_file,
    "Every open page follows within seconds; it holds from the next message on.",
)
PICTURES_KEY = "kt.looks"
PICTURES_FACES_KEY = "kt.looks.faces"
PICTURES_SIZE_KEY = "kt.looks.size"
PICTURES_MOVES_KEY = "kt.looks.moves"


def _save_pictures(here: Any, new: dict[str, Any]) -> None:
    kept: dict[str, Any] = {}
    switches = {
        "shown": PICTURES_KEY,
        "faces": PICTURES_FACES_KEY,
        "moves": PICTURES_MOVES_KEY,
    }
    for name, key in switches.items():
        if name in new:
            kept[key] = {None: None, True: "1", False: "0"}[new[name]]
    if "size" in new:
        kept[PICTURES_SIZE_KEY] = new["size"]
    save_prefs(kept, user_id=here.reach.user_id, everywhere=True)


PICTURES = group(
    [
        Value(
            "shown",
            "all of them, on or off",
            lambda here: _now(here).get(PICTURES_KEY, "1") != "0",
            switch,
        ),
        Value(
            "faces",
            "in lists, on tabs and beside messages, on or off",
            lambda here: _now(here).get(PICTURES_FACES_KEY, "1") != "0",
            switch,
        ),
        Value(
            "size",
            "the figure on the message box of every chat (the desk pet): none, small, "
            "medium or large; on a phone it is small unless it is none",
            lambda here: _now(here).get(PICTURES_SIZE_KEY, "small"),
            one_of("none", "small", "medium", "large"),
        ),
        Value(
            "moves",
            "whether the figures are animated, on or off: when off each shows one still "
            "picture that changes only with what the creature does; default follows the "
            "motion setting of each device",
            lambda here: _now(here).get(PICTURES_MOVES_KEY, "1") != "0",
            switch,
        ),
    ],
    _save_pictures,
    "All devices of the user take it over their own, open pages within seconds.",
    same=_SAME,
)
DISPLAY = _group(
    {
        "zoom": ("kt-desktop-zoom", f"on a computer: {_ZOOM}", _zoom),
        "phone_zoom": ("kt-mobile-zoom", f"on a phone: {_ZOOM}", _zoom),
        "text_size": (
            "kt-reading-size",
            "of all text of the page, with its buttons: smaller, default or larger. For "
            "the chat, the files or another place alone see settings/text-size",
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


def _text(given: Any) -> str:
    if not isinstance(given, str) or not given.strip():
        raise ValueError(given)
    return given.strip()


# What the desktop app keeps itself: its page tells it here and takes what is set.
DESKTOP_KEY = "kt.desktop."
_ON = "on or off"
_DESKTOP = {
    "tray": ("closeToTray", f"{_ON}: closing the window leaves it in the tray", switch),
    "start_at_login": ("autostart", _ON, switch),
    "start_hidden": ("startHidden", f"{_ON}: a start at login shows no window", switch),
    "shortcut": (
        "summonShortcut",
        "keys that bring it to the front, such as Ctrl+Alt+K; default for none",
        _text,
    ),
    "keep_awake": (
        "keepAwake",
        "whether the computer stays awake while creatures work: never, running, or "
        "running-on-ac (only on mains power)",
        one_of("never", "running", "running-on-ac"),
    ),
    "reopen_windows": (
        "restorePopouts",
        f"{_ON}: windows of single sessions open again at the next start",
        switch,
    ),
    "answer_from_notifications": ("notifyActions", _ON, switch),
    "window_material": (
        "windowMaterial",
        "none, auto, mica or acrylic",
        one_of("none", "auto", "mica", "acrylic"),
    ),
    "explorer_menu": (
        "explorerVerbs",
        f"{_ON}: 'Open with KohakuTerrarium' in the Windows Explorer",
        switch,
    ),
}
DESKTOP = _group(
    {name: (DESKTOP_KEY + key, *rest) for name, (key, *rest) in _DESKTOP.items()},
    "The desktop app takes it when its window is open, else at its next start; what "
    "this computer does not have stays as it is. 'none' as the old value means that "
    "the app has not told it yet.",
)

__all__ = [
    "DESKTOP",
    "DESKTOP_KEY",
    "DISPLAY",
    "LANGUAGES",
    "LOOK",
    "NOTIFICATIONS",
    "OPEN_FILE",
    "OPEN_FILE_KEY",
    "PICTURES",
    "PICTURES_FACES_KEY",
    "PICTURES_KEY",
    "PICTURES_MOVES_KEY",
    "PICTURES_SIZE_KEY",
]
