"""What the host of a laboratory has set for all creatures, as its workers know it."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from typing import Any

from kohakuterrarium.terrarium.creature.host_resources import engine_of
from kohakuterrarium.terrarium.spawn.settings import SpawnSettings, parse_settings


@dataclass(frozen=True)
class HostSettings:
    """``never_asks``: no creature asks before it changes something, by the ``decision``
    of that name."""

    never_asks: bool = False
    spawn: SpawnSettings = field(default_factory=SpawnSettings)
    decision: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "HostSettings":
        return cls(
            bool(data.get("never_asks")),
            parse_settings(data.get("spawn")),
            str(data.get("decision") or ""),
        )


def settings_of_host(source: Any) -> HostSettings | None:
    """What the host told the engine of the creature behind ``source``.

    None where the files of this computer hold: on the host itself, without a
    laboratory, and with a host that does not tell.
    """
    return getattr(engine_of(source), "settings_of_host", None)


__all__ = ["HostSettings", "settings_of_host"]
