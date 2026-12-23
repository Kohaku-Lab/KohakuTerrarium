"""One thing that is open, as an audit page or ``kt doctor`` shows it."""

from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.studio.audit.texts import TEXTS

# Who can make use of it: other people, or only whoever runs this KohakuTerrarium.
OTHERS = "others"
OWNER = "owner"
# Nothing is open: something that is good to know. No page counts it as new.
NOTE = "note"


@dataclass(frozen=True)
class Finding:
    """An open thing; nothing is refused because of it.

    ``items`` names where it holds, each with a ``label`` and what a page needs
    to act on it. ``fix`` names what its button does, for each item when there
    are items with their own; it is empty when only the text can help.
    """

    id: str
    level: str
    values: dict[str, str] = field(default_factory=dict)
    items: tuple[dict[str, Any], ...] = ()
    fix: str = ""

    def as_dict(self) -> dict[str, Any]:
        """Plain data, with the English words for whoever has no others."""
        title, meaning = TEXTS[self.id]
        return {
            "id": self.id,
            "level": self.level,
            "values": self.values,
            "items": [dict(item) for item in self.items],
            "fix": self.fix,
            "title": title.format(**self.values),
            "meaning": meaning.format(**self.values),
        }


__all__ = ["NOTE", "OTHERS", "OWNER", "Finding"]
