"""What one shipped model is written as."""

from typing import Any

from kohakuterrarium.llm.presets.groups import Group, router_levels

# Key of a preset that KT keeps for the configs that name it and offers to nobody:
# the name to take instead at the same provider, empty when there is no newer one.
SUCCESSOR = "successor"

Body = dict[str, Any]
Shelf = dict[str, Body]


def shipped(
    model: str,
    context: int,
    output: int,
    *,
    window: int = 0,
    body: dict[str, Any] | None = None,
    groups: dict[str, Group] | None = None,
    small: bool = False,
    instead: str | None = None,
    takes: str = "",
    **fields: Any,
) -> Body:
    """A preset of ``model`` that works with ``context`` tokens of its ``window``.

    ``small`` marks the model for work beside a creature; ``instead`` makes the
    preset one that is kept and not offered; ``takes`` names what the model gets
    beside text.
    """
    preset: Body = {
        "model": model,
        "max_context": context,
        "max_output": output,
        "context_window": window or context,
        **fields,
    }
    if body:
        preset["extra_body"] = body
    if groups:
        preset["variation_groups"] = groups
    if small:
        preset["background"] = True
    if takes:
        preset["takes"] = takes.split()
    if instead is not None:
        preset[SUCCESSOR] = instead
    return preset


def routed(
    model: str,
    context: int,
    output: int,
    levels: str | Group = "",
    start: str = "",
    **rest: Any,
) -> Body:
    """A preset behind OpenRouter that thinks at ``start`` of its ``levels``."""
    body = dict(rest.pop("body", {}))
    groups = dict(rest.pop("groups", {}))
    if levels:
        body = {"reasoning": {"enabled": True, "effort": start}, **body}
        if not start:
            del body["reasoning"]["effort"]
        group = router_levels(levels) if isinstance(levels, str) else levels
        groups = {"reasoning": group, **groups}
    return shipped(model, context, output, body=body, groups=groups, **rest)


__all__ = ["Body", "SUCCESSOR", "Shelf", "routed", "shipped"]
