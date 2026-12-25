"""Rows of a session's event log, written short."""


def row(event_id, kind="", at=None, path=None, **fields):
    """One event; ``at`` is its turn and branch, ``path`` the branches before it."""
    event = {"type": kind, **fields}
    if event_id is not None:
        event["event_id"] = event_id
    if at is not None:
        event["turn_index"], event["branch_id"] = at
    if path is not None:
        event["parent_branch_path"] = path
    return event


def exchange(first_id, at, path, name):
    """What the user asked, ``U<name>``, and what was answered, ``R<name>``."""
    return [
        row(first_id, "user_message", at, path, content=f"U{name}"),
        row(first_id + 1, "text_chunk", at, path, content=f"R{name}"),
    ]
