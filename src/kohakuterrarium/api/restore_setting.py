"""Whether a server brings back the sessions that ran when it went down.

``KT_AUTO_RESUME=0`` (``kt serve --no-resume``) turns it off; on by default.
"""

import os

_OFF = {"0", "false", "off", "no"}


def auto_resume_enabled() -> bool:
    return os.environ.get("KT_AUTO_RESUME", "1").strip().lower() not in _OFF


__all__ = ["auto_resume_enabled"]
