"""Keep a copy of a machine's sessions at its host: one end sends, the other writes.

The end that writes is ``session/mirror/writer.py``.
"""

from kohakuterrarium.utils.deferred import lazy_exports

_ASK = "kohakuterrarium.session.sync.ask"
_WRITER = "kohakuterrarium.session.mirror.writer"
_EXPORTS = {
    "NAMESPACE": "kohakuterrarium.session.sync.wire",
    "SAVED_PATHS_FILE": "kohakuterrarium.session.mirror.files",
    "SESSION_ENDED": _WRITER,
    "SessionEventTee": "kohakuterrarium.session.sync.send",
    "SessionMirrorWriter": _WRITER,
    "announce_copy": _ASK,
    "complete_mirror": "kohakuterrarium.session.sync.complete",
    "held_channels": _ASK,
    "mirror_ends": _ASK,
    "part_sent": _ASK,
    "send_channel_message": _ASK,
    "wanted_part": _ASK,
    "withdraw_session": _ASK,
}

__all__ = list(_EXPORTS)

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)
