"""Which saved sessions of Gems are still to be opened after a start."""

from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.api.caller.session_folders import SessionFolders
from kohakuterrarium.session import run_state
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.studio.gems.saved import gems_folder, saved_gems
from kohakuterrarium.utils.deferred import deferred

if TYPE_CHECKING:
    from kohakuterrarium.studio.gems.record.model import GemState

load_gem = deferred("kohakuterrarium.studio.gems.record.folder:load_gem")

_ENDED = (run_state.STOP_CRASH, run_state.STOP_SHUTDOWN)


def say_gems_coming(app: Any, folders: SessionFolders, rows: Iterable[dict]) -> None:
    """Give the sessions of Gems that are being opened ``stop_reason`` ``coming``.

    ``rows`` have the ``name`` of a session of ``folders`` (requires blocking).
    """
    keeper = getattr(app.state, "gem_keeper", None)
    ended = [row for row in rows if row.get("stop_reason") in _ENDED]
    if keeper is None or not ended:
        return
    looked = not keeper.may_come()
    roots = {gems_folder(folder) for folder, _owner in folders.listed()}
    gems = [load_gem(path) for root in roots for path in saved_gems(root)]
    coming = {
        normalize_session_stem(Path(gem.state.session_path))
        for gem in gems
        if gem is not None and _comes(gem.state, looked)
    }
    for row in ended:
        if row.get("name") in coming:
            row["stop_reason"] = run_state.STOP_COMING


def _comes(state: "GemState", looked: bool) -> bool:
    """Whether its session is being opened, or will be once the Gems are looked for."""
    if not state.session_path or state.last_wake is None:
        return False
    # Until then its own word is of the time before.
    return not looked or (run_state.is_this_boot(state.boot_id) and state.loads)


__all__ = ["say_gems_coming"]
