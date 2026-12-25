"""A provider's own model list as picker items, and what choosing one saves.

The rows come from ``llm/presets/drafts.py::catalog_rows``: each carries the preset it is
saved under, or the draft it would be saved as.
"""

from typing import Any

from kohakuterrarium.builtins.ktui.models.items import model_items, selector_of
from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.llm.profiles.context import format_context_size

OFFER = "offer:"
AGAIN = "again:"
SAVED_AS = "model"
READ_AGAIN = "read this list again"


def group_of(provider: str) -> str:
    return say("{provider} · all", provider=provider)


def model_label(name: str, model_id: str) -> str:
    """A listed model by its name and id; the filter finds both."""
    return f"{name} · {model_id}" if name and name != model_id else model_id


def offer_items(provider: str, rows: list[dict], current: str) -> list[dict[str, Any]]:
    """Picker items for ``rows``; ``current`` is the creature's ``provider/name@…`` id."""
    return [_offer_item(provider, row, current) for row in rows]


def _offer_item(provider: str, row: dict[str, Any], current: str) -> dict[str, Any]:
    preset = row.get("latest_preset") or row.get("preset") or {}
    item = model_items([{**preset, "provider": provider}], current)[0]
    item["value"] = f"{OFFER}{provider}/{row['id']}"
    item["group"] = group_of(provider)
    if preset.get("model", row["id"]) != row["id"]:
        # a saved preset of this name runs another model
        item["label"] = model_label(preset["name"], preset["model"])
    else:
        item["label"] = model_label(row.get("name") or "", row["id"])
    names = row.get("preset_choices") or []
    if names:
        using = next((n for n in names if _runs(current, provider, n)), None)
        item["current"] = using is not None
        item["choices"] = [[SAVED_AS, list(names)]]
        item["chosen"] = {SAVED_AS: using or names[0]}
        item["detail"] = None
        return item
    item["detail"] = " · ".join(filter(None, (_context(preset), _saved(row)))) or None
    return item


def _runs(current: str, provider: str, name: str) -> bool:
    return current.partition("@")[0] == f"{provider}/{name}"


def _context(preset: dict[str, Any]) -> str:
    used, window = preset.get("max_context"), preset.get("context_window")
    if not used:
        return ""
    size = format_context_size(used)
    if not window or window <= used:
        return say("{size} context", size=size)
    window = format_context_size(window)
    return say("{size} of {window} context", size=size, window=window)


def _saved(row: dict[str, Any]) -> str:
    if row.get("latest_preset"):
        return say("updates {name}", name=row["latest_preset"]["name"])
    if row.get("has_preset"):
        return say("saved as {name}", name=row["preset"]["name"])
    return ""


def notice_item(provider: str, text: str) -> dict[str, Any]:
    """The one line of a provider that gives no list; choosing it asks again."""
    why, *answered = text.split("\n")
    return {
        "label": why,
        "detail": " · ".join([*answered, say("enter asks again")]),
        "value": f"{AGAIN}{provider}",
        "group": group_of(provider),
    }


def unread_item(text: str) -> dict[str, Any]:
    """The line in place of every provider's list, when the providers are not known."""
    return {**notice_item("", text), "group": say("providers")}


def with_lists(items: list[dict[str, Any]], names: list[str]) -> list[dict[str, Any]]:
    """``items`` with a group for the own list of each provider in ``names``, next to its
    presets. A group starts with the line that reads the list again."""
    out = list(items)
    for name in names:
        line = {**notice_item(name, say(READ_AGAIN)), "detail": None}
        last = max((i for i, it in enumerate(out) if it["group"] == name), default=None)
        out.insert(len(out) if last is None else last + 1, line)
    return out


def save_request(row: dict[str, Any]) -> dict[str, Any] | None:
    """What has to be saved before ``row`` can be used: a new preset, a saved one with the
    provider's current facts, or nothing."""
    if row.get("preset_choices"):
        return None
    if not row.get("has_preset"):
        return {**row["preset"], "create_only": True, "catalog_model_id": row["id"]}
    latest = row.get("latest_preset")
    return dict(latest) if latest else None


def offer_selector(provider: str, row: dict[str, Any], answer: Any) -> str:
    """The ``/model`` argument for a chosen row and its options."""
    choices = dict(answer.get("choices") or {}) if isinstance(answer, dict) else {}
    if row.get("preset_choices"):
        name = choices.get(SAVED_AS) or row["preset_choices"][0]
        return f"{provider}/{name}"
    preset = row.get("latest_preset") or row["preset"]
    return selector_of({"value": f"{provider}/{preset['name']}", "choices": choices})
