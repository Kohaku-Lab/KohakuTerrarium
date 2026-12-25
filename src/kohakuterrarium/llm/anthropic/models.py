"""What a Claude model accepts in a Messages request, read from its model id."""

import re
from typing import Any

CLAUDE_MODEL_RE = re.compile(
    r"claude-(?:(?P<family>opus|sonnet|haiku|fable|mythos)-(?P<major>\d+)(?:-(?P<minor>\d{1,2})(?!\d))?"
    r"|\d+(?:-\d+)?-(?:opus|sonnet|haiku))"
)
# The first version of each family that refuses a setting; an absent family never does.
SAMPLING_REFUSED_FROM = {
    "opus": (4, 7),
    "sonnet": (5, 0),
    "haiku": (5, 0),
    "fable": (0, 0),
    "mythos": (0, 0),
}
THINKING_BUDGET_REFUSED_FROM = SAMPLING_REFUSED_FROM
THINKING_OFF_REFUSED_FROM = {
    "opus": (5, 5),
    "sonnet": (5, 5),
    "fable": (0, 0),
    "mythos": (0, 0),
}
# ``between_tools`` belongs to one model.
BETWEEN_TOOLS_MODEL = ("sonnet", (5, 5))
# The first version of each family that takes a system message between the others.
SYSTEM_BETWEEN_FROM = {
    "opus": (4, 8),
    "sonnet": (5, 5),
    "haiku": (5, 5),
    "fable": (5, 0),
    "mythos": (5, 0),
}
THINKING_OFF_TYPES = {"disabled", "between_tools"}
# The first version of each family that keeps the thinking of earlier turns.
THINKING_KEPT_FROM = {
    "opus": (4, 5),
    "sonnet": (4, 6),
    "haiku": (5, 5),
    "fable": (0, 0),
    "mythos": (0, 0),
}


def claude_version(model: str | None) -> tuple[str, tuple[int, int]] | None:
    """The family and version of a Claude id; ``None`` for older and other models."""
    match = CLAUDE_MODEL_RE.search((model or "").lower())
    if not match or not match.group("family"):
        return None
    return match.group("family"), (
        int(match.group("major")),
        int(match.group("minor") or 0),
    )


def _refused(model: str | None, refused_from: dict[str, tuple[int, int]]) -> bool:
    known = claude_version(model)
    if known is None:
        return False
    family, version = known
    return family in refused_from and version >= refused_from[family]


def takes_system_between(model: str | None) -> bool:
    """Whether the model takes a ``system`` message behind a user's one."""
    known = claude_version(model)
    if known is None:
        return False
    family, version = known
    return family in SYSTEM_BETWEEN_FROM and version >= SYSTEM_BETWEEN_FROM[family]


def drops_thinking(model: str | None) -> bool:
    """Whether a new user message takes earlier thinking out of what the model reads.

    What stood behind the first dropped part is then not read from the cache.
    """
    known = claude_version(model)
    if known is None:
        return CLAUDE_MODEL_RE.search((model or "").lower()) is not None
    family, version = known
    return version < THINKING_KEPT_FROM[family]


def model_accepts_sampling(model: str | None) -> bool:
    """Whether the model accepts free values of temperature, top_p and top_k.

    Ids that are not Claude models, on Anthropic-compatible endpoints, accept them.
    """
    return not _refused(model, SAMPLING_REFUSED_FROM)


def model_accepts_thinking(model: str | None, kind: str) -> bool:
    """Whether the model accepts ``thinking.type`` ``kind``.

    Only the refusals known for a Claude model count; anything else is accepted.
    """
    match kind:
        case "enabled":
            return not _refused(model, THINKING_BUDGET_REFUSED_FROM)
        case "disabled":
            return not _refused(model, THINKING_OFF_REFUSED_FROM)
        case "between_tools":
            return claude_version(model) in (None, BETWEEN_TOOLS_MODEL)
    return True


def fit_thinking(model: str | None, extra: dict[str, Any]) -> dict[str, Any]:
    """Return ``extra`` with a ``thinking`` setting the model accepts.

    A type the model refuses becomes adaptive thinking. Where thinking was to be
    off, the effort is ``low`` unless the settings name one.
    """
    thinking = extra.get("thinking")
    if not isinstance(thinking, dict):
        return extra
    kind = str(thinking.get("type") or "")
    if model_accepts_thinking(model, kind):
        return extra
    kept = {k: v for k, v in thinking.items() if k in {"display", "block_binding"}}
    fitted = {**extra, "thinking": {"type": "adaptive", **kept}}
    if kind in THINKING_OFF_TYPES:
        fitted["output_config"] = {
            "effort": "low",
            **(extra.get("output_config") or {}),
        }
    return fitted
