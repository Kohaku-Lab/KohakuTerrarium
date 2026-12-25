"""A ``kt.ui`` node with its choices and lists worked out in one scope: what an expression
makes of ``tone="{{ bad ? … }}"`` or of the rows of a table."""

from typing import Any

from kohakuterrarium.builtins.kt_ui.components import COMPONENTS
from kohakuterrarium.builtins.kt_ui.expr import ExprError, interpolate
from kohakuterrarium.builtins.kt_ui.markup.entries import entries
from kohakuterrarium.builtins.kt_ui.markup.inline import guard
from kohakuterrarium.builtins.kt_ui.markup.words import LISTS, choice

_PROPS = {
    kind: {key: p for key, p in component.props.items() if p.kind in ("enum", "list")}
    for kind, component in COMPONENTS.items()
}


def settled(node: dict[str, Any], scope: dict[str, Any]) -> dict[str, Any]:
    """``node`` with every choice and list made; a choice that fails is left to the default."""
    kind = node.get("type", "")
    waiting = {k: p for k, p in _PROPS.get(kind, {}).items() if _waits(node.get(k))}
    if not waiting:
        return node
    out = dict(node)
    for key, prop in waiting.items():
        made = _made(out.pop(key), scope)
        if prop.kind == "enum":
            made = choice(key, made, prop.choices)
            if made is None:
                continue
        elif isinstance(made, (list, dict)) and (shape := LISTS.get(f"{kind}.{key}")):
            made = entries(shape, made)
        out[key] = made
    return out


def _waits(value: Any) -> bool:
    if isinstance(value, str):
        return "{{" in value
    if isinstance(value, dict):
        value = value.values()
    return isinstance(value, (list, type({}.values()))) and any(map(_waits, value))


def _made(value: Any, scope: dict[str, Any]) -> Any:
    """``value`` with its templates evaluated; one that fails stays a template."""
    if isinstance(value, list):
        return [_made(entry, scope) for entry in value]
    if isinstance(value, dict):
        return {key: _made(entry, scope) for key, entry in value.items()}
    if not isinstance(value, str) or "{{" not in value:
        return value
    try:
        made = interpolate(value, scope)
    except ExprError:
        return value
    return guard(made) if isinstance(made, str) else made


__all__ = ["settled"]
