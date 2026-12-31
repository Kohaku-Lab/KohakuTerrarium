"""What the host of a laboratory has set for all creatures, as its workers know it."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from typing import Any

from kohakuterrarium.core.config.attention import AttentionRule
from kohakuterrarium.terrarium.attention.settings import (
    parse_settings as parse_attention,
)
from kohakuterrarium.terrarium.spawn.settings import SpawnSettings, parse_settings


@dataclass(frozen=True)
class HostSettings:
    """``never_asks``: no creature asks before it changes something, by the ``decision``
    of that name. ``attention``: when channel messages are read. ``projects`` are the
    places of the saved projects on that worker. ``for_all``: what is said there about
    asking holds for everyone who uses the host, not for one account."""

    never_asks: bool = False
    spawn: SpawnSettings = field(default_factory=SpawnSettings)
    decision: str = ""
    attention: AttentionRule = field(default_factory=AttentionRule)
    projects: tuple[dict[str, Any], ...] = ()
    for_all: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "HostSettings":
        return cls(
            bool(data.get("never_asks")),
            parse_settings(data.get("spawn")),
            str(data.get("decision") or ""),
            parse_attention(data.get("attention")),
            tuple(one for one in data.get("projects") or () if isinstance(one, dict)),
            bool(data.get("for_all", True)),
        )
