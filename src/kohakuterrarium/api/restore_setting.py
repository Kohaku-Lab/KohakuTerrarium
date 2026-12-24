"""Whether a server brings back the sessions that ran when it went down.

``KT_AUTO_RESUME=0`` (``kt serve --no-resume``) turns it off; on by default.
"""

from kohakuterrarium.utils.switches import AUTO_RESUME


def auto_resume_enabled() -> bool:
    return AUTO_RESUME.read(True)


__all__ = ["auto_resume_enabled"]
