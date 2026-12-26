"""What the user chose for the page: what goes with them, and what belongs to one device.

``shared`` has the preferences of a user, ``belongs`` says which of them are a device's
own, and ``devices`` keeps those for each device.
"""

from kohakuterrarium.studio.identity.ui_prefs.belongs import names_of_the_device
from kohakuterrarium.studio.identity.ui_prefs.devices import (
    THIS_COMPUTER,
    at_this_computer,
    devices_path,
    here,
    load_for,
    merge_devices,
    save_for,
)
from kohakuterrarium.studio.identity.ui_prefs.shared import (
    DEFAULTS,
    EVERYWHERE,
    keep_first,
    language_of,
    load_prefs,
    save_prefs,
    set_everywhere,
    ui_prefs_path,
)

__all__ = [
    "DEFAULTS",
    "EVERYWHERE",
    "THIS_COMPUTER",
    "at_this_computer",
    "devices_path",
    "here",
    "keep_first",
    "language_of",
    "load_for",
    "load_prefs",
    "merge_devices",
    "names_of_the_device",
    "save_for",
    "save_prefs",
    "set_everywhere",
    "ui_prefs_path",
]
