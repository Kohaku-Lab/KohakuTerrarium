"""What a Gems or a Symbiont changed in the settings, in the words the page has for it."""

from typing import Any

from kohakuterrarium.terminal.ktui.pages.settings.rows import option_name
from kohakuterrarium.terminal.ktui.words import say

# ``group.value`` as ``kt_set`` names them. What is missing here is a name itself: a
# package, a plugin, a creature.
LABELS = {
    "look.theme": "Theme",
    "look.language": "Language",
    "display.zoom": "Size of the whole page",
    "display.phone_zoom": "Size of the whole page on a phone",
    "display.text_size": "Text size",
    "notifications.notifications": "System notifications",
    "notifications.notify_waiting": "Notify when a creature waits for you",
    "notifications.notify_done": "Notify when an answer is finished",
    "notifications.notify_words": "Show the beginning of the message",
    "notifications.sound": "Attention sounds",
    "notifications.sound_waiting": "Sound when a creature waits for you",
    "notifications.sound_done": "Sound when an answer is finished",
    "notifications.title": "Numbers in the window title",
    "notifications.badge_done": "Marks for new answers",
    "notifications.badge_waiting": "Marks for what waits for you",
    "notifications.badge_icon": "Marks on the browser icon",
    "notifications.window": "Desktop window attention",
    "models.default": "Default model",
    "picture-model.model": "Model for pictures",
    "picture-model.last_pictures": "Last pictures",
    "compaction-model.model": "Model for compaction",
    "session-summary.source": "Written by",
    "session-summary.every_n_turns": "Again after how many turns",
    "session-summary.model": "Summary model",
    "image-context.count": "How many pictures of a conversation Codex models see (usually 50)",
    "spawn.first": "Below each of the first generation",
    "spawn.ratio": "Each further generation gets",
    "approvals.ask": "Ask before changes",
    "logs.keep_days": "Delete after days",
    "downloads.kind": "Where files come from",
    "downloads.own": "Addresses of your own",
    "open-file.tell": "Tell creatures which file is open",
    "pictures.shown": "Pictures of creatures and Gems",
    "pictures.size": "Size in the chat",
    "pictures.moves": "Animated figures",
    "node.process": "Where creatures run",
    "updates.at_start": "Automatic updates",
    "updates.channel": "Which versions",
    "updates.stay_on": "Pinned version",
    "updates.source": "Release source",
    "computer-places.browser": "Creatures have a browser",
    "computer-places.places": "Where creatures work",
    "computer-places.network": "Internet",
    "computer-places.project_folder": "Project folder",
    "gems.name": "Name",
    "gems.purpose": "What would you like it to help with?",
    "gems.model": "Model",
    "gems.looks_after": "Folders you care about most",
    "gems.creature": "Made from",
    "gems.rhythm": "Rhythm",
    "gems.slots": "Fixed times",
    "gems.wakes_on": "What happens on your phone",
    "gems.own_ideas": "Changes it thought of itself",
    "gems.browser": "A browser of its own",
    "gems.computer": "A computer of its own",
    "gems.compact_at": "Length of its conversation",
    "gems.stickers": "Stickers",
    "gems.remembers": "Remember earlier things",
    "tray.tray": "Keep running in the tray",
    "tray.start_at_login": "Start at login",
    "tray.start_hidden": "Start in the tray",
    "tray.shortcut": "Summon shortcut",
    "tray.keep_awake": "Keep the computer awake",
    "tray.reopen_windows": "Reopen session windows",
    "tray.answer_from_notifications": "Answer approvals from notifications",
    "tray.window_material": "Window material",
    "tray.explorer_menu": "Open folders from Explorer",
    "at-login.start_at_login": "Start at login",
}
VALUES = {
    "on": "on",
    "off": "off",
    "none": "not set",
    "not there": "not installed",
}
VALUES_OF = {
    "look.theme": {"dark": "Dark", "light": "Light", "system": "As the system"},
    "display.text_size": {
        "default": "Default",
        "smaller": "Smaller",
        "larger": "Larger",
    },
    "pictures.size": {"small": "Small", "medium": "Medium", "large": "Large"},
    "session-summary.source": {
        "llm": "The model",
        "compaction": "Compaction summary",
        "heuristic": "First prompt",
    },
    "gems.rhythm": {
        "day": "A day of its own",
        "patrol": "Rounds",
        "steady": "One thing after another",
    },
    "gems.own_ideas": {
        "branch": "On a branch of its own",
        "in_place": "Directly in the project",
    },
    "node.process": {"same": "In the server", "separate": "In a process of their own"},
    "updates.at_start": {
        "manual": "Never look for one by itself",
        "notify-on-launch": "Notify me on launch",
        "auto-on-launch": "Install on launch",
    },
    "updates.channel": {"stable": "Stable", "beta": "Beta", "nightly": "Nightly"},
    "tray.keep_awake": {
        "never": "Never",
        "running": "While creatures work",
        "running-on-ac": "While creatures work, on mains power",
    },
    "tray.window_material": {
        "none": "Off",
        "auto": "Follow the system",
        "mica": "Mica",
        "acrylic": "Acrylic",
    },
}
# the title of a group, before labels that say too little without it
TITLES = {
    "logs": "Log files",
    "spawn": "How many creatures a creature may add",
    "session-summary": "Session summaries",
    "computer-places": "Where creatures work",
}


def changed_text(entry: dict[str, Any]) -> str:
    """``label: old → new`` for each value of one ``set`` entry of a diary."""
    group = str(entry.get("setting") or "")
    return say("; ").join(_change(group, one) for one in entry["changes"])


def _change(group: str, change: dict[str, Any]) -> str:
    name = str(change["name"])
    owner, key = say(TITLES[group]) if group in TITLES else "", name
    if group == "gems":
        owner, _, key = name.rpartition(" ")
    at = f"{group}.{key}"
    label = name
    if at in LABELS:
        label = " · ".join(dict.fromkeys(filter(None, (owner, say(LABELS[at])))))
    was, now = (_value(at, str(change[side])) for side in ("was", "now"))
    return say("{name}: {value}", name=label, value=f"{was} → {now}")


def _value(at: str, value: str) -> str:
    if at == "look.language":
        return option_name("language", value)
    known = VALUES_OF.get(at, {}).get(value) or VALUES.get(value)
    return say(known) if known else value


__all__ = ["changed_text"]
