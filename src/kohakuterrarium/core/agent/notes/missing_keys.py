"""The secrets that a saved session names and this computer does not have."""

from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.files import CONFIG_NAMES
from kohakuterrarium.core.config.foreign.held_guards import ROW
from kohakuterrarium.core.config.secrets.fields import Place
from kohakuterrarium.core.config.secrets.home import filled_options, name_of
from kohakuterrarium.core.conversation.file_note import KEY_MISSING
from kohakuterrarium.core.recovery.budget import tell_note


class MissingKeys:
    """What a resumed creature works without, for the user and for its next save."""

    def __init__(self) -> None:
        # The mark of each secret of its config that is nowhere.
        self.marks: dict[Place, str] = {}
        self._options: list[Place] = []
        self._told: set[Place] = set()

    def options(self, saved: Any) -> Any:
        """Saved options with their secrets; one that is not here is left out."""
        filled, missing = filled_options(saved)
        self._options += [place for place in missing if place not in self._options]
        return filled

    def tell(self, agent: Any) -> None:
        """Show a line for each secret once the creature runs and has its session."""
        if not agent.is_running or agent.session_store is None:
            return
        untold = {at: one for at, one in self.marks.items() if at not in self._told}
        self._told |= untold.keys()
        file = _config_file(agent.config.agent_path) if untold else ""
        notes = [
            {
                "key": ".".join(place),
                **(
                    {"file": file}
                    if file
                    else {"command": f"kt config key set {name_of(marked)}"}
                ),
            }
            for place, marked in untold.items()
        ]
        notes += [{"key": ".".join(at), "options": at[0]} for at in self._options]
        self._options = []
        if agent.output_router is not None:
            for note in notes:
                tell_note(agent.output_router, {"kind": KEY_MISSING, **note})


def saved_options(agent: Any, row: str, saved: Any) -> Any:
    """The options that a session keeps for ``agent`` under ``row``, with their secrets.

    Those that name a program or an address unknown here stay out.
    """
    left = getattr(agent, "left_out", None)
    if left is not None:
        saved = left.options(row, saved)
        if row == ROW:
            saved = left.guards.options(agent, saved)
    known = getattr(agent, "missing_keys", None)
    return (known or MissingKeys()).options(saved)


def _config_file(folder: Path | None) -> str:
    files = [folder / name for name in CONFIG_NAMES] if folder else []
    return next((str(file) for file in files if file.is_file()), "")


__all__ = ["MissingKeys", "saved_options"]
