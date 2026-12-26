"""kt.ui inputs, buttons and forms as kohakutui controls.

Each handler adds to a ``mount.Box`` and talks to its block through ``box.ui`` (a
``block.BlockUi``): ``value(name)`` reads state, ``bind(spec, place, name, keys)`` makes a
control write it, ``on_select(spec, place, callback)`` runs a button (``place`` is
``ui.key(node, scope)``), ``live`` says whether the block takes input (closed and not frozen; a
block still streaming or frozen draws its controls static).
"""

from collections.abc import Callable
from typing import Any

from kohakutui.ui import Field, Stack, Text
from rich.cells import cell_len

from kohakuterrarium.builtins.kt_ui.expr import ExprError, evaluate, interpolate
from kohakuterrarium.builtins.kt_ui.values import truthy
from kohakuterrarium.terminal.ktui.ui.links import push_button
from kohakuterrarium.terminal.ktui.ui.mount import Box, mount
from kohakuterrarium.terminal.ktui.ui.values import flag, number, options, text
from kohakuterrarium.terminal.ktui.words import say

CONTROLS = {
    "number": "number",
    "slider": "slider",
    "text_input": "text",
    "select": "select",
    "radio": "radio",
    "toggle": "toggle",
    "checkbox": "checkbox",
    "date": "date",
    "rating": "rating",
}
# a choice of at most this many, in this many columns, shows all of them
SHOWN_OPTIONS, SHOWN_COLUMNS = 4, 40


def control(parent: Box, node: dict, scope: dict) -> None:
    """One input bound to a state entry."""
    ui = parent.ui
    name = node.get("bind")
    kind = CONTROLS[node["type"]]
    current = ui.value(name)
    if kind in ("toggle", "checkbox"):
        current = truthy(current)
    elif kind == "rating" and current is None:
        current = 0
    choices = options(node.get("options"), scope)
    if kind in ("select", "radio"):
        wide = sum(cell_len(c["label"]) + 4 for c in choices)
        shown = len(choices) <= SHOWN_OPTIONS and wide <= SHOWN_COLUMNS
        kind = "radio" if shown else "select"
    spec = Field(
        control=kind,
        label=text(node.get("label"), scope),
        value=current,
        options=choices or None,
        min=number(node.get("min"), scope),
        max=number(node.get("max"), scope),
        step=number(node.get("step"), scope),
        placeholder=text(node.get("placeholder"), scope) or None,
        disabled=not ui.live,
    )
    parent.add(spec)
    if ui.live and isinstance(name, str):
        place = ui.key(node, scope)
        ui.bind(spec, place, name, "text" if kind == "date" else kind)


def resolve_deep(raw: Any, scope: dict) -> Any:
    """``data`` with every string's templates evaluated, nested lists and maps included; a
    failing expression gives None (a tool gets data, not the display placeholder "?").
    """
    if isinstance(raw, dict):
        return {k: resolve_deep(v, scope) for k, v in raw.items()}
    if isinstance(raw, list):
        return [resolve_deep(v, scope) for v in raw]
    if isinstance(raw, str):
        try:
            return interpolate(raw, scope)
        except ExprError:
            return None
    return raw


def bound_names(node: Any) -> list[str]:
    """The state entries the inputs under ``node`` write."""
    names: list[str] = []
    stack = [node]
    while stack:
        current = stack.pop()
        if not isinstance(current, dict):
            continue
        if isinstance(current.get("bind"), str):
            names.append(current["bind"])
        stack.extend(current.get("children") or [])
        stack.append(current.get("child"))
    return names


def button(parent: Box, node: dict, scope: dict) -> None:
    """``set`` changes state; then ``message`` is said as the user or, in a tool's widget,
    ``send`` posts the named widget message with ``data``. Disabled draws it muted."""
    ui = parent.ui
    label = text(node.get("label"), scope) or "OK"
    if flag(node.get("disabled", False), scope) or not ui.live:
        parent.add(Text(f"[ {label} ]", tone="faint" if ui.live else "muted"))
        return
    tone = "danger" if node.get("style") == "danger" else None
    drawn = push_button(parent, label, tone)
    ui.on_select(drawn.spec, ui.key(node, scope), presser(ui, node, scope))


def presser(ui: Any, node: dict, scope: dict) -> Callable[[Any], bool]:
    """What pressing the button ``node`` does; it returns whether something was sent."""
    setmap = node.get("set") if isinstance(node.get("set"), dict) else {}

    def press(_: Any) -> bool:
        if isinstance(node.get("message"), str) and ui.doubled():
            return False
        changes = {}
        for key, expr in setmap.items():
            try:
                changes[key] = evaluate(expr, scope)
            except ExprError:
                continue
        if changes:
            ui.set_state(changes)
        after = {**scope, **changes}
        # as on the web: ``message`` (what markup ``send=`` becomes) is said as the user;
        # ``send`` names a widget message, which an inline block has nowhere to send
        if isinstance(node.get("message"), str):
            return ui.send(text(node["message"], after))
        if ui.widget and isinstance(node.get("send"), str):
            data = resolve_deep(node.get("data") or {}, after)
            return ui.message(node["send"], data if isinstance(data, dict) else {})
        return False

    return press


def form(parent: Box, node: dict, scope: dict) -> None:
    """Its inputs, then one submit button: ``message`` said as the user, once, or (a tool's
    widget) the ``send`` widget message carrying the bound values and ``data``."""
    ui = parent.ui
    key = ui.key(node, scope)
    sent = ui.remembered(key, False)
    submit = {
        "type": "button",
        "label": node.get("submit") or say("Submit"),
        "message": node.get("message"),
        "send": node.get("send"),
    }
    if ui.widget and not isinstance(node.get("message"), str):
        data = {name: scope.get(name) for name in bound_names(node)}
        extra = resolve_deep(node.get("data") or {}, scope)
        submit["data"] = {**data, **(extra if isinstance(extra, dict) else {})}
    press = presser(ui, submit, scope)

    def send(_: Any) -> None:
        # the tool that owns a widget says when it is done; a reply's form is said once
        if not ui.doubled() and press(None) and not ui.widget:
            ui.remember(key, True, draw=True)

    live = ui.live
    ui.live = live and not sent
    box = parent.add(Stack(gap=1))
    inputs = box.add(Stack(gap=0, align_labels=True))
    for child in node.get("children") or []:
        mount(inputs, child, scope)
    ui.live = live
    if sent:
        box.add(Text(say("✓ sent"), tone="muted"))
        ui.settle("sent")
    elif not live:
        button(box, submit, scope)
    else:
        drawn = push_button(box, text(submit["label"], scope))
        ui.on_select(drawn.spec, key, send)


HANDLERS = {
    **{kind: control for kind in CONTROLS},
    "button": button,
    "form": form,
}

__all__ = ["CONTROLS", "HANDLERS"]
