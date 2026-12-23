"""Read a history page that shares its branch paths as a client does."""


def with_paths(page: dict) -> dict:
    """``page`` with every event's full path rebuilt from the page's list of paths."""
    history = dict(page["history_page"])
    paths, previous = [], []
    for kept, added in history.pop("branch_paths"):
        previous = previous[:kept] + added
        paths.append(previous)
    events = []
    for event in page["events"]:
        event = dict(event)
        if "parent_branch_path_ref" in event:
            event["parent_branch_path"] = paths[event.pop("parent_branch_path_ref")]
        events.append(event)
    return {**page, "events": events, "history_page": history}
