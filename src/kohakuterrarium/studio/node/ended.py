"""What a node process that ended was doing, for the log of the server."""

from pathlib import Path

from kohakuterrarium.studio.gems.record.folder import GemFolder
from kohakuterrarium.studio.gems.saved import gems_folder, saved_gems
from kohakuterrarium.studio.sessions.live.after_start import at_work, rows_of
from kohakuterrarium.studio.sessions.live.registry import path_key


def was_doing(session_dir: str | Path, boot_id: str) -> list[str]:
    """What ``boot_id`` brought back or had at work when it ended (requires blocking)."""
    found, named = [], set()
    for row in rows_of(session_dir):
        if row.get("coming") == boot_id:
            did = "brought back"
        elif (row.get("starting") or {}).get("boot") == boot_id:
            did = "started"
        else:
            continue
        found.append(f"{did} the session {Path(row['path']).stem}")
        named.add(path_key(row["path"]))
    working = sorted(Path(path).stem for path in at_work(session_dir, boot_id) - named)
    found += [f"a turn in the session {name}" for name in working]
    for path in saved_gems(gems_folder(Path(session_dir))):
        gem = GemFolder(path).load()
        if gem is None or gem.state.boot_id != boot_id:
            continue
        if gem.state.loads:
            found.append(f"brought back the Gem {gem.name}")
        elif gem.state.open_wake is not None:
            found.append(f"a wake of the Gem {gem.name}")
    return found


__all__ = ["was_doing"]
