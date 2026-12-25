"""The rules of a sandbox for the programs that places start on this computer."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.modules.plugin.base import PluginBlockError
from kohakuterrarium.utils.program_limits import FolderLimits, ProgramPolicy


@dataclass(frozen=True)
class HeldPrograms:
    """A policy whose refusal is that of a place which cannot be used."""

    policy: ProgramPolicy

    def confined(
        self,
        argv: list[str],
        folder: Path | None,
        *,
        write_allow: Sequence[str] = (),
    ) -> list[str]:
        """See :class:`ProgramPolicy`; raises ``PlaceUnavailableError`` instead."""
        try:
            return self.policy.confined(argv, folder, write_allow=write_allow)
        except PluginBlockError as exc:
            raise PlaceUnavailableError(str(exc)) from exc

    def limits_for(self, folder: Path | None) -> FolderLimits:
        return self.policy.limits_for(folder)
