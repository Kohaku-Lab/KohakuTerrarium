"""What the two terminal pages with the settings of Drives say alike."""

INT_FIELDS: list[tuple[str, str]] = [
    ("active ones per creature, at most", "max_active_per_creature"),
    ("waiting turns per graph, at most", "max_pending_per_graph"),
    ("turns in a row for a drive, at most", "max_consecutive_drive_turns"),
    ("turns begun at the same time", "dispatcher_concurrency"),
    ("tries of a turn that fails", "retry.max_attempts"),
]
BROKEN = "The settings file is not right. Repair it first."
CHANGED_ELSEWHERE = (
    "The settings were changed elsewhere meanwhile; here they are. "
    "Make your changes again."
)
SAVED = "Saved. The running KT still works with the former settings."
SAVED_LOOSELY = (
    "Saved. The running KT still works with the former settings. A power cut right now "
    "could lose the file on this disk."
)
OUTCOMES = {
    "applied_live": "The new settings are in use.",
    "restart_required": "The new settings are used once KT starts again.",
    "rejected": "The new settings were not taken.",
}

__all__ = [
    "BROKEN",
    "CHANGED_ELSEWHERE",
    "INT_FIELDS",
    "OUTCOMES",
    "SAVED",
    "SAVED_LOOSELY",
]
