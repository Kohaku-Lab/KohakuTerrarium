"""Permgate options a spawned creature runs with: its parent's, made stricter."""

from dataclasses import dataclass
from typing import Any

from kohakuterrarium.utils.tool_names import current_tool_names, whole_tool_names


@dataclass(frozen=True)
class _Gate:
    """What one set of options asks about."""

    named: frozenset[str]
    allowed: frozenset[str]
    everything: bool
    skips_unchanging: bool

    @classmethod
    def of(cls, options: dict[str, Any]) -> "_Gate":
        gated = frozenset(current_tool_names(options.get("gated_tools") or []))
        allowed = frozenset(whole_tool_names(options.get("allowlist") or []))
        return cls(
            named=gated - allowed - {"*"},
            allowed=allowed,
            everything=not gated or "*" in gated,
            skips_unchanging=bool(options.get("skip_unchanging")),
        )


def child_options(
    parent: dict[str, Any], configured: dict[str, Any] | None
) -> dict[str, Any]:
    """``parent``'s options, asking also where ``configured`` asks.

    ``configured`` is what the child's own config sets, ``None`` when it runs
    no gate. A tool passes unasked only where both let it pass, and the shorter
    ``timeout_s`` counts.
    """
    options = {
        **parent,
        "gated_tools": list(parent.get("gated_tools") or []),
        "allowlist": list(parent.get("allowlist") or []),
        "skip_unchanging": bool(parent.get("skip_unchanging")),
    }
    if configured is None:
        return options
    ours, theirs = _Gate.of(parent), _Gate.of(configured)
    named = ours.named | theirs.named
    everything = [gate for gate in (ours, theirs) if gate.everything]
    match everything:
        case []:
            gated = sorted(
                current_tool_names([*parent["gated_tools"], *configured["gated_tools"]])
            )
            allowed = set(gated) - named
        case [one]:
            gated, allowed = ["*", *sorted(named)], one.allowed - named
        case _:
            gated = ["*", *sorted(named)]
            allowed = ours.allowed & theirs.allowed
    options["gated_tools"] = gated
    options["allowlist"] = sorted(allowed)
    options["skip_unchanging"] = bool(everything) and all(
        gate.skips_unchanging for gate in everything
    )
    limits = [
        float(value)
        for value in (parent.get("timeout_s"), configured.get("timeout_s"))
        if value is not None
    ]
    options["timeout_s"] = min(limits, default=None)
    if configured.get("surface") in ("modal", "chat"):
        options["surface"] = configured["surface"]
    return options


def asks_less(now: dict[str, Any], then: dict[str, Any]) -> bool:
    """Whether some tool that ``now`` asks about would pass unasked with ``then``."""
    ours, theirs = _Gate.of(now), _Gate.of(then)
    unsure = theirs.allowed if theirs.everything else frozenset()
    if ours.everything:
        return (
            not theirs.everything
            or bool(unsure - ours.allowed)
            or (theirs.skips_unchanging and not ours.skips_unchanging)
            or bool(ours.named - theirs.named and theirs.skips_unchanging)
        )
    missing = ours.named - theirs.named
    if not theirs.everything:
        return bool(missing)
    return bool(missing & unsure) or bool(missing and theirs.skips_unchanging)
