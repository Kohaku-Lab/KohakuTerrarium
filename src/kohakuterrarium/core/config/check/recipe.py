"""What a terrarium recipe says and KT does not use."""

from typing import Any

from kohakuterrarium.core.config.check.notes import CREATURE_KEYS, slips

_RECIPE_KEYS = frozenset({"name", "creatures", "channels", "root", "max_creatures"})
_MEMBER_KEYS = frozenset(
    {"channels", "output_log", "output_log_size", "privileged", "config"}
)
_CHANNEL_KEYS = frozenset({"type", "description"})


def _member_notes(place: str, entry: Any) -> list[str]:
    """Slips in the keys that only a member of a recipe has."""
    if not isinstance(entry, dict):
        return []
    own = {key: entry[key] for key in entry if key not in CREATURE_KEYS}
    notes = [
        note
        for key in own
        for note in slips(place, {key: None}, _MEMBER_KEYS)
        # A slip of a key every creature has is told when the creature is built.
        if not list(slips(place, {key: None}, CREATURE_KEYS))
    ]
    wired = entry.get("channels")
    notes += slips(f"{place}.channels", wired, {"listen", "can_send"})
    if isinstance(wired, dict) and "send" in wired and "can_send" not in wired:
        notes.append(
            f"`{place}.channels.send` is a key KT does not know; "
            "did you mean `can_send`?"
        )
    return notes


def recipe_notes(raw: Any) -> list[str]:
    """One sentence for each key of a recipe file that looks like a known one."""
    recipe = raw.get("terrarium", raw) if isinstance(raw, dict) else None
    if not isinstance(recipe, dict):
        return []
    notes = list(slips("", raw, {"terrarium"})) if "terrarium" not in raw else []
    notes += slips("", recipe, _RECIPE_KEYS)
    listed = recipe.get("creatures")
    for i, entry in enumerate(listed if isinstance(listed, list) else ()):
        name = entry.get("name") if isinstance(entry, dict) else None
        notes += _member_notes(f"creatures.{name or i}", entry)
    channels = recipe.get("channels")
    for name, channel in channels.items() if isinstance(channels, dict) else ():
        notes += slips(f"channels.{name}", channel, _CHANNEL_KEYS)
    return notes
