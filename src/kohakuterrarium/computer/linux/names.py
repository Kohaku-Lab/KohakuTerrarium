"""Names of desks, and the clock of this computer."""

import hashlib
import time

from kohakuterrarium.computer.places.protocol import Desk
from kohakuterrarium.utils.config_dir import config_path


def home_name() -> str:
    """A short name of this KohakuTerrarium's config folder; two never share desks."""
    return hashlib.sha256(str(config_path().resolve()).encode()).hexdigest()[:12]


def desk_name(desk: Desk) -> str:
    """One name per creature, session and KohakuTerrarium."""
    whole = "\0".join((home_name(), desk.session, desk.creature))
    return hashlib.sha256(whole.encode()).hexdigest()[:16]


def time_zone() -> str:
    """The present offset of this computer's clock, as ``TZ`` writes it: ``<+08>-8``."""
    minutes = time.localtime().tm_gmtoff // 60
    hours, rest = divmod(abs(minutes), 60)
    ahead, behind = ("+", "-") if minutes >= 0 else ("-", "+")
    return f"<{ahead}{hours:02}{rest:02}>{behind}{hours}:{rest:02}"
