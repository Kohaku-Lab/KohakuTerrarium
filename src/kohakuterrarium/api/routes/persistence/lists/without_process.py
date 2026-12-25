"""What waits in running sessions while the process they run in does not tell it."""

from pathlib import Path
from typing import Any

from kohakuterrarium.api.routes.persistence.lists.cut_off import noted_in
from kohakuterrarium.studio.node.sessions.here import directory_of
from kohakuterrarium.studio.persistence.projects.paths import normalize_node
from kohakuterrarium.studio.persistence.session_index import get_session_index_default
from kohakuterrarium.studio.persistence.session_index.refresh import reconcile_guarded


def say_what_files_say(
    service: Any, session_dir: Path, rows: list[dict[str, Any]]
) -> None:
    """Ask the files what waits in the live ``rows`` of a node process that ended (blocking).

    From its end until the next one has told all it runs, what is known of it was said
    before, and a question may have been answered or declined in the file since. Nobody
    stands still for one then. A session that was ended since is left out.
    """
    directory = directory_of(service)
    if directory is None or directory.is_current:
        return
    own = [row for row in rows if row["is_live"] and not normalize_node(row["node_id"])]
    if not own:
        return
    index = get_session_index_default(session_dir)
    reconcile_guarded(session_dir, index, full_rescan=False)
    saved = {str(entry.get("name") or ""): entry for entry in index.stored()}
    for row in own:
        entry = saved.get(row["saved_name"] or "") or {}
        if entry.get("status") == "completed" and entry["conversation_open"] is False:
            rows.remove(row)
            continue
        asked = entry.get("questions") or []
        row["questions"] = [{**question, "wait": False} for question in asked]
        row["stopped_drives"] = entry.get("stopped_drives") or []
        row["cut_off"] = noted_in(entry)
        row["waiting"], row["asks"] = [], []
        if row["turn"] and row["turn"]["state"] == "waiting":
            row["turn"] = None


__all__ = ["say_what_files_say"]
