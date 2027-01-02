"""The rows of xAI's model lists, in the words of an OpenAI-style list."""

from typing import Any

# Of an API key, and of a sign-in with the Grok CLI.
_SITES = (
    "https://api.grok.com/v1",
    "https://api.x.ai/v1",
    "https://cli-chat-proxy.grok.com/v1",
)


def is_xai(base_url: str) -> bool:
    return base_url.rstrip("/") in _SITES


def plain_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """``rows`` with their ids and thinking levels where every list has them.

    A sign-in names a model by ``model`` and its levels as objects; an API key has the
    levels below ``capabilities``. What xAI keeps hidden is left out.
    """
    return [_plain(row) for row in rows if not _said(row, "hidden")]


def _plain(row: dict[str, Any]) -> dict[str, Any]:
    levels, default = _levels(row)
    plain = {
        "context_window": _said(row, "contextWindow", "context_window"),
        "id": _said(row, "model", "modelId", "id"),
        "max_output_tokens": _said(row, "maxCompletionTokens", "max_completion_tokens"),
        "effort": {"supported_levels": levels, "default_level": default},
    }
    return {**row, **{name: value for name, value in plain.items() if value}}


def _levels(row: dict[str, Any]) -> tuple[list[str], str]:
    listed = _said(row, "reasoningEfforts", "reasoning_efforts")
    default = _said(row, "reasoningEffort", "reasoning_effort")
    if not listed and isinstance(able := row.get("capabilities"), dict):
        listed = able.get("reasoning_effort")
        default = able.get("default_reasoning_effort")
    levels = []
    for one in listed if isinstance(listed, list) else ():
        level = one.get("value") if isinstance(one, dict) else one
        if not isinstance(level, str) or not level:
            continue
        levels.append(level)
        if isinstance(one, dict) and one.get("default") is True:
            default = level
    return levels, default if isinstance(default, str) else ""


def _said(row: dict[str, Any], *names: str) -> Any:
    """The first of ``names`` that the row, or its ``_meta``, has a value for."""
    meta = row.get("_meta")
    for place in (row, meta if isinstance(meta, dict) else {}):
        for name in names:
            if place.get(name):
                return place[name]
    return None


__all__ = ["is_xai", "plain_rows"]
